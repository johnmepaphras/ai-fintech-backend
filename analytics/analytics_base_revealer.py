import os
import logging

from langchain_core.tools import tool
from app.ingest.df_query_system import DataFrameQuerySystem
from app.models.llms import get_llm
from app.ingest.excel_loader import load_excel_files

logger = logging.getLogger(__name__)

llm = get_llm(llm='azure-4omini')

# load xlsx files as dataframes
xlsx_path = os.path.join(os.getcwd(), 'app', 'static', 'retail_sample_data')
dataframes = load_excel_files(xlsx_path)

query_system = DataFrameQuerySystem(llm=llm)
for k,v in dataframes.items():
    query_system.add_dataframe(name=k, df=v)

@tool
def financial_analytics_tool(query: str) -> str:
    """ Use this tool to answer any financial analytics related questions """
    logger.warning('---IN ANALYTICS---')

    try:
        result = query_system.process_user_query(user_prompt=query)
        logger.warning('%s', result)
    except Exception as err:
        logging.error('financial analytics error= %s', err)
    return result

