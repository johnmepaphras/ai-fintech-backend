import logging
import os
from typing import Annotated, Any, AsyncGenerator, Dict, List, Optional

import pandas as pd
import structlog
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import AzureChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.graph.message import AnyMessage, add_messages
from langgraph.types import Command, interrupt
from pydantic import BaseModel, Field, validator
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from typing_extensions import TypedDict

from app.services.retail_v1 import DB_SCHEMA_PROMPT

# logger = structlog.get_logger()
logger = logging.getLogger()

mysql_db_url = "mysql+mysqldb://root:ird43DsT0GKBqCXWroaODHzVUx5ACcc3AP4S3ZkrlKb6S5gEcBr7JiDuJV15v7BT@4.213.225.179:3306/default"
engine = create_engine(mysql_db_url, pool_pre_ping=True)


# AZURE_OPENAI_API_KEY
# AZURE_OPENAI_API_KEY
model = AzureChatOpenAI(
    azure_deployment=os.getenv('AZURE_DEPLOYMENT'),
    api_version="2023-06-01-preview",  # anything for now
    temperature=1,
    max_tokens=None,
    timeout=None,
    max_retries=2,
)

# ── Defaults (overridden at runtime by get_user_inputs node) ──
DEFAULT_OOS_HORIZON_DAYS      = 30
DEFAULT_SALES_DROP_THRESHOLD  = 0.20
DEFAULT_DISCOUNT_SPIKE_PCT    = 0.15
DEFAULT_AGING_DAYS            = 30
DEFAULT_AGING_VALUE_THRESHOLD = 50_000
DEFAULT_STORE_CODE     = "STORE25"

class CheckResult(TypedDict):
    check_name: str
    sql_query:  str
    data:       Optional[list[dict]]
    status:     str                    # "success" | "error"
    error:      Optional[str]
    alert:      Optional[str]          # Final human-readable insight

class State(TypedDict):
    store_code:             str
    # ── User-supplied thresholds ──
    oos_horizon_days:       int
    sales_drop_threshold:   float
    discount_spike_pct:     float
    aging_days:             int
    aging_value_threshold:  float
    # ── Runtime fields ──
    checks:          list[CheckResult]
    current_check:   int
    errors:          list[str]
    final_report:    Optional[str]

# Phase 1
# ========
# Send Query + SQL schemas
# Generate SQL
# Validate SQL
# Exdecute SQL
# Send Query + SQL output to LLM for user readablae plots, tables, reports
# retail_sql_analyzer(query=data.query)


def init_workflow(state: State) -> dict:
    logger.info("▶ init_workflow")

    checks: list[CheckResult] = [
        {
            "check_name": "fast_mover_oos",
            "sql_query":  "",
            "data":       None,
            "status":     "pending",
            "error":      None,
            "alert":      None,
        },
        {
            "check_name": "sales_drop_diagnosis",
            "sql_query":  "",
            "data":       None,
            "status":     "pending",
            "error":      None,
            "alert":      None,
        },
        {
            "check_name": "margin_leakage",
            "sql_query":  "",
            "data":       None,
            "status":     "pending",
            "error":      None,
            "alert":      None,
        },
        {
            "check_name": "inventory_aging",
            "sql_query":  "",
            "data":       None,
            "status":     "pending",
            "error":      None,
            "alert":      None,
        },
    ]

    return {
        "store_code":    state.get("store_code", DEFAULT_STORE_CODE),
        "checks":        checks,
        "current_check": 0,
        "errors":        [],
        "final_report":  None,
    }


def _prompt_float(label: str, default: float) -> float:
    """Prompt user for a float, falling back to default on empty/invalid input."""
    raw = input(f"  {label} [{default}]: ").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        print(f"  ⚠️  Invalid input, using default: {default}")
        return default

def _prompt_int(label: str, default: int) -> int:
    """Prompt user for an int, falling back to default on empty/invalid input."""
    raw = input(f"  {label} [{default}]: ").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        print(f"  ⚠️  Invalid input, using default: {default}")
        return default

def _prompt_str(label: str, default: str) -> str:
    """Prompt user for an str, falling back to default on empty/invalid input."""
    raw = input(f"  {label} [{default}]: ").strip()
    if not raw:
        return default
    try:
        return raw
    except ValueError:
        print(f"  ⚠️  Invalid input, using default: {default}")
        return default

def get_user_inputs(state: State) -> dict:
    logger.info("▶ get_user_inputs")

    _threshold_llm = model.bind_tools([MonitoringThresholds])

    # Seed the conversation with a friendly opening
    messages = [
        SystemMessage(content=_THRESHOLD_SYSTEM_PROMPT),
    ]

    # Get the LLM's opening question
    response = _threshold_llm.invoke(messages)
    messages.append(response)

    while True:
        # Check if the LLM has decided it has enough info and called the tool
        tool_calls = getattr(response, "tool_calls", [])
        if tool_calls:
            tool_args = tool_calls[0]["args"]
            try:
                thresholds = MonitoringThresholds(**tool_args)
            except Exception:
                # Validation failed — ask the LLM to try again
                messages.append(HumanMessage(content="Some values seem invalid. Please confirm the thresholds again."))
                response = _threshold_llm.invoke(messages)
                messages.append(response)
                continue

            # All values collected — show confirmation and break
            summary = (
                f"Got it! Here's what I'll use:\n"
                f"  • OOS horizon:          {thresholds.oos_horizon_days} days\n"
                f"  • Sales drop alert:     {thresholds.sales_drop_threshold*100:.0f}%\n"
                f"  • Discount spike alert: {thresholds.discount_spike_pct*100:.0f}%\n"
                f"  • Aging threshold:      {thresholds.aging_days} days\n"
                f"  • Aging value cutoff:   ₹{thresholds.aging_value_threshold:,.0f}\n"
                f"  • Store code:   {thresholds.store_code}\n"
                f"Running the monitoring checks now..."
            )
            interrupt(summary)   # Show confirmation; any reply from user resumes the graph
            break

        # No tool call yet — surface the LLM's question to the user via interrupt
        llm_message = response.content if isinstance(response.content, str) else str(response.content)
        user_reply = interrupt(llm_message)

        # Append user reply and re-invoke
        messages.append(HumanMessage(content=user_reply))
        response = _threshold_llm.invoke(messages)
        messages.append(response)

    return {
        "oos_horizon_days":      thresholds.oos_horizon_days,
        "sales_drop_threshold":  thresholds.sales_drop_threshold,
        "discount_spike_pct":    thresholds.discount_spike_pct,
        "aging_days":            thresholds.aging_days,
        "aging_value_threshold": thresholds.aging_value_threshold,
    }



SQL_SYSTEM_PROMPT = """
You are an expert MySQL query writer for a multi-chain mobile retail business.
Your job is to write a single, valid MySQL query for ONE specific monitoring check.

DATABASE SCHEMA:

TABLE: sales_all_in_one_live
  -- Identifiers & Dates
  ID                    int
  INVOICE_DATE          date
  -- Store Dimensions
  STORE_CODE            varchar(10)
  STORE_NAME            varchar(60)
  CITY                  varchar(255)
  REGION                varchar(255)
  STATE                 varchar(255)
  -- Product Dimensions
  ITEM_CODE             int
  ITEM_DESCRIPTION      varchar(255)
  ITEM_CATEGORY         varchar(255)
  ACTUAL_ITEM           varchar(255)       -- human-readable SKU name
  BRAND_NAME            varchar(255)
  PRODUCT_GROUP         varchar(60)
  SECTION               varchar(60)
  MODELNO               varchar(255)
  -- Financials
  SALES_QTY             double(23,6)
  GROS_RATE             double(23,6)       -- gross selling rate per unit
  DISC_AMT              double(23,6)       -- discount amount
  TAX_AMT               double(23,6)
  TOTAL_SALES           double(19,2)       -- net revenue
  COST_PRICE            decimal(53,0)
  GROS_PROFIT           decimal(53,2)      -- use this for margin calculations
  -- Staff
  RSM                   varchar(255)
  ARSM                  varchar(255)
  ASM                   varchar(255)
  DRSM                  varchar(255)
  CARE_TAKER            varchar(255)
  -- Flags (filter these out in every sales query)
  SRN_FLAG              varchar(255)       -- exclude 'Y'
  SALE_TYPE             varchar(4)         -- exclude 'DEMO'
  DEMO_FLAG             char(1)            -- exclude 'Y'
  DUMMY_FLAG            char(1)            -- exclude 'Y'
  -- Store Metadata
  BRANCH_TYPE           varchar(255)
  FRANCH_TYPE           varchar(255)
  STORE_CATEGORY        varchar(45)
  STORE_OPENED_DATE     date
  -- Computed/Generated Columns (use freely, already indexed)
  computed_fiscal_year          varchar(10)   -- e.g. 'FY2024-25'
  computed_fiscal_month_order   tinyint       -- 1=Apr, 12=Mar
  computed_month                tinyint       -- calendar month
  computed_month_name           varchar(3)    -- 'Jan', 'Feb', ...
  computed_day_of_week          tinyint       -- 1=Sun ... 7=Sat
  computed_day_name             varchar(10)   -- 'Mon', 'Tue', ...
  computed_week_num             tinyint       -- from FY_WEEK field
  computed_price_breakup_1      varchar(20)   -- broad price bands
  computed_price_breakup_2      varchar(20)   -- granular price bands

TABLE: stock
  -- Identifiers
  ID                    int
  BRANCH_CODE           varchar(255)       -- matches STORE_CODE in sales
  BRANCH_NAME           varchar(255)
  ITEM_CODE             int                -- join key to sales_all_in_one_live
  ITEM_NAME             varchar(255)
  ACTUAL_ITEM           varchar(255)       -- human-readable SKU name
  ITEM_CATEGORY         varchar(255)
  BRAND                 varchar(255)
  MODELNO               varchar(255)
  -- Stock Detail
  IMEI_SERIAL_NO        varchar(255)
  IMEI_STATUS           varchar(255)
  QTY                   int                -- current units in stock
  OVERALL_AGE           int                -- days since first inward
  FIRST_INWARD_DATE     date               -- use for aging calculations
  -- Pricing
  ORIG_PURCHASE_RATE    float(53,0)
  PURCHASE_RATE         float(53,0)
  SELLING_PRICE         float(53,0)
  COST_PRICE            float(53,0)        -- use for stock value = COST_PRICE * QTY
  LANDING_PRICE         float(53,0)
  HOLDING_COST          decimal(16,2)
  -- Dimensions
  SECTION               varchar(255)
  PRODUCT               varchar(60)
  CITY                  varchar(255)
  STATE                 varchar(255)
  REGION                varchar(255)
  STORE_CATEGORY        varchar(255)
  -- Staff
  RSM                   varchar(255)
  ARSM                  varchar(255)
  ASM                   varchar(255)
  DRSM                  varchar(255)
  CARE_TAKER            varchar(255)
  TEAMLEADER            varchar(255)
  -- Flags
  DEMO_FLAG             char(1)            -- exclude 'Y'
  STORE_CLOSED          varchar(1)
  -- Computed/Generated Columns (already indexed)
  computed_age_bucket   varchar(20)        -- 'upto 1 week', '1-2 weeks', '1-3 Months', etc.
  computed_price_bucket varchar(15)        -- price band of SELLING_PRICE
  computed_stock_value  decimal(15,2)      -- SELLING_PRICE * QTY (pre-computed)

IMPORTANT NOTES:
  - There is NO DISCOUNT_PCT or MARGIN column. Derive them:
      Discount %  → DISC_AMT / NULLIF(GROS_RATE * SALES_QTY, 0)
      Margin %    → GROS_PROFIT / NULLIF(TOTAL_SALES, 0)
  - There is NO REP_CODE column. Use CARE_TAKER or ASM as the rep proxy.
  - Stock aging: use OVERALL_AGE (days) or FIRST_INWARD_DATE. Prefer OVERALL_AGE >= :aging_days.
  - Stock value: use computed_stock_value (SELLING_PRICE * QTY) or COST_PRICE * QTY for cost-basis.
  - Join sales ↔ stock on ITEM_CODE and STORE_CODE = BRANCH_CODE.

GLOBAL FILTERS (apply to every sales query without exception):
  SRN_FLAG  != 'Y'
  SALE_TYPE != 'DEMO'
  DEMO_FLAG != 'Y'
  DUMMY_FLAG != 'Y'

RULES:
  - Return ONLY the raw SQL query. No markdown, no explanation, no backticks.
  - Use CURDATE() for all date arithmetic.
  - Hard-code threshold values directly (e.g. WHERE OVERALL_AGE >= 30).
  - Guard every division with NULLIF() to prevent divide-by-zero.
  - Always end with LIMIT 20 unless the check produces a single aggregate row.

MONITORING CHECKS YOU MAY BE ASKED TO WRITE:

1. FAST-MOVER OOS RISK
   - Top-selling SKUs (last 30 days) where stock covers ≤ :oos_horizon days of run-rate.
   - Run-rate = SUM(SALES_QTY) / 30.
   - Join to stock on ITEM_CODE + BRANCH_CODE = STORE_CODE; LEFT JOIN so NULL stock = OOS.
   - Include: ITEM_CODE, ACTUAL_ITEM, Total_Sales_Qty, Avg_Daily_RunRate,
              Current_Stock_Qty, Projected_Days_To_OOS, OOS_Status.
   - OOS_Status CASE: stock IS NULL or = 0 → 'OOS Now', else 'Projected OOS in N days'.
   - Guard Projected_Days_To_OOS with NULLIF(Avg_Daily_RunRate, 0).

2. SALES DROP DIAGNOSIS
   - Compare SUM(TOTAL_SALES) for last 7 days vs prior 7 days for the store.
   - Flag if drop % > :drop_threshold.
   - ASP proxy = SUM(TOTAL_SALES) / NULLIF(COUNT(*), 0).
   - Include: STORE_CODE, Current_Revenue, Baseline_Revenue, Drop_Pct,
              Avg_Basket_Size, Txn_Count.

3. MARGIN LEAKAGE / DISCOUNT SPIKE
   - Flag CARE_TAKER / SKU combos where derived Avg_Discount_Pct > :discount_threshold (last 30 days).
   - Avg_Discount_Pct = SUM(DISC_AMT) / NULLIF(SUM(GROS_RATE * SALES_QTY), 0).
   - Total_Margin_Lost = SUM(DISC_AMT).
   - Include: STORE_CODE, CARE_TAKER, ITEM_CODE, ACTUAL_ITEM,
              Avg_Discount_Pct, Total_Margin_Lost, Txn_Count.
   - Order by Total_Margin_Lost DESC.

4. INVENTORY AGING / DEAD STOCK
   - Use stock table. Flag items where OVERALL_AGE >= :aging_days AND QTY > 0
     AND DEMO_FLAG != 'Y' AND BRANCH_CODE = '<store>'.
   - Stock_Value = COST_PRICE * QTY (cost basis).
   - Filter: Stock_Value >= :aging_value_threshold.
   - Include: ITEM_CODE, ACTUAL_ITEM, QTY, FIRST_INWARD_DATE, OVERALL_AGE,
              computed_age_bucket, Stock_Value, BRANCH_CODE.
   - Order by OVERALL_AGE DESC.
"""



CHECK_PROMPTS = {
    "fast_mover_oos": (
        "Write the FAST-MOVER OOS RISK query for store :store_code, "
        "flagging SKUs projected OOS within :oos_horizon days."
    ),
    "sales_drop_diagnosis": (
        "Write the SALES DROP DIAGNOSIS query for store :store_code, "
        "flagging a drop exceeding :drop_threshold vs the prior 7-day baseline."
    ),
    "margin_leakage": (
        "Write the MARGIN LEAKAGE / DISCOUNT SPIKE query for store :store_code, "
        "flagging reps/SKUs where avg discount > :discount_threshold over last 30 days."
    ),
    "inventory_aging": (
        "Write the INVENTORY AGING / DEAD STOCK query for branch :store_code, "
        "items unsold for > :aging_days days with stock value >= :aging_value_threshold."
    ),
}

class MonitoringThresholds(BaseModel):
    """Call this tool once you have collected all six monitoring thresholds from the user and the store_code."""
    store_code: str = Field(
        default=DEFAULT_STORE_CODE,
        description="The store code",
    )
    oos_horizon_days: int = Field(
        default=DEFAULT_OOS_HORIZON_DAYS,
        description="Flag SKUs projected to go OOS within this many days based on run-rate.",
    )
    sales_drop_threshold: float = Field(
        default=DEFAULT_SALES_DROP_THRESHOLD,
        description="Revenue drop fraction vs prior 7 days that triggers a sales alert. E.g. 0.20 = 20%.",
    )
    discount_spike_pct: float = Field(
        default=DEFAULT_DISCOUNT_SPIKE_PCT,
        description="Average discount fraction above which a rep/SKU is flagged for margin leakage. E.g. 0.15 = 15%.",
    )
    aging_days: int = Field(
        default=DEFAULT_AGING_DAYS,
        description="Number of days stock must be held before it is considered aging / dead stock.",
    )
    aging_value_threshold: float = Field(
        default=DEFAULT_AGING_VALUE_THRESHOLD,
        description="Minimum cost-basis stock value (₹) for an aging item to be included in the report.",
    )

_THRESHOLD_SYSTEM_PROMPT = f"""You are a friendly retail monitoring assistant helping configure an alert system.

Your job is to collect five monitoring thresholds from the user through natural conversation:
  1. oos_horizon_days      — how many days ahead to flag OOS risk          (default: {DEFAULT_OOS_HORIZON_DAYS})
  2. sales_drop_threshold  — revenue drop % that triggers a sales alert    (default: {DEFAULT_SALES_DROP_THRESHOLD*100:.0f}%)
  3. discount_spike_pct    — discount % that flags margin leakage           (default: {DEFAULT_DISCOUNT_SPIKE_PCT*100:.0f}%)
  4. aging_days            — days in stock before item is considered aging  (default: {DEFAULT_AGING_DAYS})
  5. aging_value_threshold — min stock value (₹) to include aging items     (default: ₹{DEFAULT_AGING_VALUE_THRESHOLD:,})
  6. store_code      — the store code          (default: {DEFAULT_STORE_CODE})

RULES:
- Ask naturally — you can collect multiple values in one question if the user seems comfortable.
- Accept plain numbers ("20 days", "15%", "50000") and convert them to the correct type/scale
  (percentages entered as whole numbers like "20" should be stored as 0.20).
- If the user says "default", "skip", or gives no value, use the default shown above.
- Once you have a confident value for ALL five fields, call the `MonitoringThresholds` tool
  with the collected values. Do not call the tool until all five are known.
- Keep responses concise and conversational. Do not bullet-list every field every turn —
  only ask for what is still missing.
"""

class SQLQuery(BaseModel):
    """SQL Query in MySQL dialect based on the user query and the database schema"""
    sql_query: str = Field(..., desciption="SQL Query")

def generate_sql(state: State) -> dict:
    logger.info("▶ generate_sql")
    checks = list(state["checks"])

    for i, check in enumerate(checks):
        prompt = CHECK_PROMPTS[check["check_name"]]
        # Inline the parameter hints so the LLM knows the values
        prompt = (
            prompt
            .replace(":store_code",           f"'{state['store_code']}'")
            .replace(":oos_horizon",           str(state["oos_horizon_days"]))
            .replace(":drop_threshold",        str(state["sales_drop_threshold"]))
            .replace(":discount_threshold",    str(state["discount_spike_pct"]))
            .replace(":aging_days",            str(state["aging_days"]))
            .replace(":aging_value_threshold", str(state["aging_value_threshold"]))
        )

        messages = [
            SystemMessage(content=SQL_SYSTEM_PROMPT),
            HumanMessage(content=prompt),
        ]
        try:
            response = model.invoke(messages)
            sql = response.content.strip()
            checks[i] = {**check, "sql_query": sql}
            logger.info(f"  ✓ SQL generated for: {check['check_name']}")
        except Exception as e:
            checks[i] = {**check, "status": "error", "error": str(e)}
            logger.error(f"  ✗ SQL generation failed for {check['check_name']}: {e}")

    return {"checks": checks}


import re

DANGEROUS_PATTERNS = re.compile(
    r"\b(DROP|TRUNCATE|DELETE|INSERT|UPDATE|ALTER|CREATE|GRANT|REVOKE)\b",
    re.IGNORECASE,
)

def validate_sql(state: State) -> dict:
    logger.info("▶ validate_sql")
    checks = list(state["checks"])

    for i, check in enumerate(checks):
        if check["status"] == "error" or not check["sql_query"]:
            continue

        sql = check["sql_query"]

        if not sql.strip().upper().startswith("SELECT") and "WITH" not in sql.strip().upper()[:10]:
            checks[i] = {**check, "status": "error", "error": "Query must be a SELECT or CTE."}
            continue

        if DANGEROUS_PATTERNS.search(sql):
            checks[i] = {**check, "status": "error", "error": "Dangerous SQL keyword detected."}
            continue

        checks[i] = {**check, "status": "validated"}
        logger.info(f"  ✓ Validated: {check['check_name']}")

    return {"checks": checks}


def execute_sql(state: State) -> dict:
    logger.info("▶ execute_sql")
    checks = list(state["checks"])

    for i, check in enumerate(checks):
        if check["status"] != "validated":
            logger.warning(f"  Skipping {check['check_name']} (status={check['status']})")
            continue

        try:
            with engine.connect() as conn:
                result = conn.execute(text(check["sql_query"]))
                if result.returns_rows:
                    data = [dict(row) for row in result.mappings()]
                else:
                    data = [{"row_count": result.rowcount}]

            checks[i] = {**check, "data": data, "status": "success"}
            logger.info(f"  ✓ Executed: {check['check_name']} → {len(data)} rows")

        except SQLAlchemyError as e:
            err = str(e.__dict__.get("orig", e))
            checks[i] = {**check, "status": "error", "error": err}
            logger.error(f"  ✗ SQL execution failed for {check['check_name']}: {err}")

    return {"checks": checks}

POST_SYSTEM_PROMPT = """
You are a retail operations analyst for a multi-chain mobile retail business.
Given raw query results for a specific monitoring check, write a concise alert message
(3-5 sentences) for top management. Be specific: mention SKU names, quantities, ₹ values,
store codes, and rep codes where available. Suggest a concrete next action.
If no issues found, say "No issues detected for this check."
Output plain text only.
"""

def post_processor(state: State) -> dict:
    logger.info("▶ post_processor")
    checks     = list(state["checks"])
    report_parts: list[str] = []

    for i, check in enumerate(checks):
        header = f"\n{'='*60}\n🔍 {check['check_name'].replace('_',' ').upper()}\n{'='*60}"

        if check["status"] == "error":
            alert = f"❌ Check failed: {check['error']}"
            checks[i] = {**check, "alert": alert}
            report_parts.append(f"{header}\n{alert}")
            continue

        if not check["data"]:
            alert = "✅ No issues detected for this check."
            checks[i] = {**check, "alert": alert}
            report_parts.append(f"{header}\n{alert}")
            continue

        # Ask LLM to interpret results
        user_msg = (
            f"Check: {check['check_name']}\n"
            f"Store: {state['store_code']}\n"
            f"Results ({len(check['data'])} rows):\n"
            f"{check['data'][:10]}"       # Pass up to 10 rows to keep prompt tight
        )
        try:
            response = model.invoke([
                SystemMessage(content=POST_SYSTEM_PROMPT),
                HumanMessage(content=user_msg),
            ])
            alert = response.content.strip()
        except Exception as e:
            alert = f"⚠️ Could not generate insight: {e}"

        checks[i] = {**check, "alert": alert}
        report_parts.append(f"{header}\n{alert}")
        logger.info(f"  ✓ Alert generated for: {check['check_name']}")

    final_report = "\n".join(report_parts)
    print("\n" + "★"*60)
    print("  RETAIL MONITORING REPORT")
    print("★"*60)
    print(final_report)

    return {"checks": checks, "final_report": final_report}

initial_state_factory: State = {
    "store_code":            DEFAULT_STORE_CODE,
    "oos_horizon_days":      DEFAULT_OOS_HORIZON_DAYS,
    "sales_drop_threshold":  DEFAULT_SALES_DROP_THRESHOLD,
    "discount_spike_pct":    DEFAULT_DISCOUNT_SPIKE_PCT,
    "aging_days":            DEFAULT_AGING_DAYS,
    "aging_value_threshold": DEFAULT_AGING_VALUE_THRESHOLD,
    "checks":                [],
    "current_check":         0,
    "errors":                [],
    "final_report":          None,
}

def build_graph():
    builder = StateGraph(State)

    builder.add_node(init_workflow)
    builder.add_node(get_user_inputs)
    builder.add_node(generate_sql)
    builder.add_node(validate_sql)
    builder.add_node(execute_sql)
    builder.add_node(post_processor)

    builder.add_edge(START, "init_workflow")
    builder.add_edge("init_workflow", "get_user_inputs")
    builder.add_edge("get_user_inputs", "generate_sql")
    builder.add_edge("generate_sql", "validate_sql")
    builder.add_edge("validate_sql", "execute_sql")
    builder.add_edge("execute_sql", "post_processor")
    builder.add_edge("post_processor", END)

    checkpointer = InMemorySaver()
    graph = builder.compile(checkpointer=checkpointer)

    # draw graph
    # data = graph.get_graph().draw_mermaid_png()
    # with open("v3.jpg", "wb") as binary_file:
    #     binary_file.write(data)

    logger.warning('Graph construction Completed')
    return graph

