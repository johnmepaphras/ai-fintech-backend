import os
import logging

from langchain_core.tools import tool

from app.llms import get_llm
from app.analytics.df_query_system import DataFrameQuerySystem
from app.analytics.excel_loader import load_excel_files

logger = logging.getLogger(__name__)

llm = get_llm()

# load xlsx files as dataframes
xlsx_path = os.path.join(os.getcwd(), "data")
logger.error("Loading XLSX files fom path %s", xlsx_path)

dataframes = load_excel_files(xlsx_path)

query_system = DataFrameQuerySystem(llm=llm)
for k, v in dataframes.items():
    query_system.add_dataframe(name=k, df=v)


@tool
def analytics_audit_tool(query: str) -> str:
    """Use this tool to answer any financial analytics and audit related questions"""
    logger.warning("---IN IA Analytics---")

    try:
        result = query_system.process_user_query(user_prompt=query)
        logger.warning("%s", result)
        return result
    except Exception as err:
        logging.error("analytics error= %s", err)
        return "Error processing query: " + str(err)
