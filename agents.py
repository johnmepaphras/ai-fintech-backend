from agno.agent import Agent
from agno.models.openai import OpenAI
from agno.db.postgres import PostgresDb
from agno.storage import AgentStorage
from agno.memory import AgentMemory
from agno.knowledge import AgentKnowledge
from agno.vectordb import PgVector
from agno.tools import tool
from app.config import get_settings
import logging

settings = get_settings()
logger = logging.getLogger(__name__)


# Custom tools for audit agents
@tool
def analyze_financial_statement(statement_data: str) -> str:
    """Analyze financial statement data for anomalies and red flags"""
    # Implement financial analysis logic
    return f"Financial analysis completed: {statement_data[:100]}..."


@tool
def check_compliance(regulation: str, data: str) -> dict:
    """Check compliance against specific regulations"""
    return {
        "regulation": regulation,
        "compliant": True,
        "findings": [],
        "recommendations": []
    }


@tool
def extract_document_data(file_path: str) -> str:
    """Extract and parse data from documents"""
    # Implement document extraction logic
    return f"Extracted data from {file_path}"


@tool
def perform_data_analytics(query: str) -> dict:
    """Perform data analytics and statistical tests"""
    return {
        "query": query,
        "results": {},
        "insights": []
    }


class AuditAgentsFactory:
    """Factory class to create and manage audit agents"""
    
    def __init__(self):
        self.db = PostgresDb(
            host=settings.POSTGRES_HOST,
            port=settings.POSTGRES_PORT,
            user=settings.POSTGRES_USER,
            password=settings.POSTGRES_PASSWORD,
            database=settings.POSTGRES_DB
        )
        
        self.vector_db = PgVector(
            collection=settings.PGVECTOR_COLLECTION,
            db_url=settings.DATABASE_URL,
            search_type="hybrid"
        )
        
        self.knowledge = AgentKnowledge(
            vector_db=self.vector_db,
            num_documents=5
        )
        
        self.model = OpenAI(
            id="gpt-4o",
            api_key=settings.OPENAI_API_KEY
        )
    
    def create_risk_assessment_agent(self) -> Agent:
        """Create Risk Assessment Agent"""
        return Agent(
            name="Risk Assessment Agent",
            role="Identify and evaluate audit risks",
            model=self.model,
            tools=[analyze_financial_statement],
            knowledge=self.knowledge,
            instructions=[
                "Analyze financial statements and operational data for risk indicators",
                "Identify control weaknesses and areas of concern",
                "Assess inherent risk, control risk, and detection risk",
                "Prioritize audit areas based on risk assessment",
                "Consider fraud risk factors",
                "Document risk assessment methodology and results",
                "Provide risk ratings (High, Medium, Low) with justification"
            ],
            markdown=True,
            show_tool_calls=True,
            learning=True,
            storage=AgentStorage(
                table_name="risk_agent_storage",
                db=self.db
            )
        )
    
    def create_compliance_agent(self) -> Agent:
        """Create Compliance Review Agent"""
        return Agent(
            name="Compliance Agent",
            role="Review regulatory and policy compliance",
            model=self.model,
            tools=[check_compliance],
            knowledge=self.knowledge,
            instructions=[
                "Review compliance with SOX, GAAP, IFRS, and industry regulations",
                "Check adherence to internal policies and procedures",
                "Identify non-compliance issues and violations",
                "Assess control design and operating effectiveness",
                "Reference latest regulatory updates and guidance",
                "Document compliance gaps and remediation recommendations",
                "Consider materiality and significance of findings"
            ],
            markdown=True,
            show_tool_calls=True,
            learning=True,
            storage=AgentStorage(
                table_name="compliance_agent_storage",
                db=self.db
            )
        )
    
    def create_evidence_collection_agent(self) -> Agent:
        """Create Evidence Collection Agent"""
        return Agent(
            name="Evidence Collection Agent",
            role="Gather and organize audit evidence",
            model=self.model,
            tools=[extract_document_data],
            knowledge=self.knowledge,
            instructions=[
                "Identify required audit evidence based on audit objectives",
                "Extract relevant documents and data from various sources",
                "Organize evidence by audit area and testing objective",
                "Maintain proper documentation and chain of custody",
                "Ensure evidence is sufficient, appropriate, and reliable",
                "Tag and categorize evidence for easy retrieval",
                "Document evidence collection process and sources"
            ],
            markdown=True,
            show_tool_calls=True,
            learning=True,
            storage=AgentStorage(
                table_name="evidence_agent_storage",
                db=self.db
            )
        )
    
    def create_testing_agent(self) -> Agent:
        """Create Analysis & Testing Agent"""
        return Agent(
            name="Testing Agent",
            role="Perform substantive testing and analytical procedures",
            model=self.model,
            tools=[perform_data_analytics, analyze_financial_statement],
            knowledge=self.knowledge,
            instructions=[
                "Design and execute substantive audit tests",
                "Perform analytical procedures on financial data",
                "Test control effectiveness through sampling",
                "Apply statistical sampling techniques",
                "Perform trend analysis and ratio analysis",
                "Test account balances and transactions",
                "Document testing procedures, results, and conclusions",
                "Identify exceptions and investigate variances"
            ],
            markdown=True,
            show_tool_calls=True,
            learning=True,
            storage=AgentStorage(
                table_name="testing_agent_storage",
                db=self.db
            )
        )
    
    def create_report_generation_agent(self) -> Agent:
        """Create Report Generation Agent"""
        return Agent(
            name="Report Agent",
            role="Draft audit findings and comprehensive reports",
            model=self.model,
            knowledge=self.knowledge,
            instructions=[
                "Summarize audit findings in clear, concise language",
                "Organize findings by severity (Critical, High, Medium, Low)",
                "Provide detailed descriptions of each finding",
                "Include root cause analysis for issues identified",
                "Develop actionable recommendations for management",
                "Create executive summaries for leadership",
                "Ensure reports follow professional auditing standards",
                "Use charts and visualizations where appropriate",
                "Include management responses and action plans"
            ],
            markdown=True,
            show_tool_calls=True,
            learning=True,
            storage=AgentStorage(
                table_name="report_agent_storage",
                db=self.db
            )
        )
    
    def create_audit_team_lead(self) -> Agent:
        """Create coordinating Audit Team Lead agent"""
        risk_agent = self.create_risk_assessment_agent()
        compliance_agent = self.create_compliance_agent()
        evidence_agent = self.create_evidence_collection_agent()
        testing_agent = self.create_testing_agent()
        report_agent = self.create_report_generation_agent()
        
        return Agent(
            name="Internal Audit Team Lead",
            role="Coordinate and manage the audit engagement",
            team=[
                risk_agent,
                compliance_agent,
                evidence_agent,
                testing_agent,
                report_agent
            ],
            model=self.model,
            knowledge=self.knowledge,
            instructions=[
                "Coordinate the audit workflow across specialized agents",
                "Ensure audit quality and completeness",
                "Maintain audit independence and objectivity",
                "Monitor progress and identify bottlenecks",
                "Escalate significant findings to human auditors",
                "Ensure all audit steps are documented properly",
                "Facilitate communication between agents",
                "Provide status updates on audit progress"
            ],
            memory=AgentMemory(
                db=self.db,
                create_user_memories=True,
                create_session_summary=True
            ),
            storage=AgentStorage(
                table_name="team_lead_storage",
                db=self.db
            ),
            markdown=True,
            show_tool_calls=True,
            learning=True,
            add_datetime_to_instructions=True
        )


# Singleton instance
_agents_factory = None


def get_agents_factory() -> AuditAgentsFactory:
    """Get or create agents factory singleton"""
    global _agents_factory
    if _agents_factory is None:
        _agents_factory = AuditAgentsFactory()
    return _agents_factory
