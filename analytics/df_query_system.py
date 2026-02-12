import pandas as pd
from langchain_experimental.agents.agent_toolkits import create_pandas_dataframe_agent
from langchain.prompts import PromptTemplate
# from langchain.chains import LLMChain
# from langchain.chains import llm
from langchain_core.output_parsers import StrOutputParser
from langchain.agents.agent_types import AgentType
from typing import Dict

class DataFrameQuerySystem:
    def __init__(self, llm):
        """
        Initialize the DataFrame Query System
        
        Args:
            openai_api_key (str): OpenAI API key for LangChain
        """
        self.llm = llm
        self.dataframes: Dict[str, pd.DataFrame] = {}
        
    def add_dataframe(self, name: str, df: pd.DataFrame) -> None:
        """
        Add a DataFrame to the system
        
        Args:
            name (str): Name identifier for the DataFrame
            df (pd.DataFrame): The DataFrame to add
        """
        self.dataframes[name] = df
        
    def select_dataframe(self, user_prompt: str) -> str:
        """
        Select appropriate DataFrame based on user prompt
        
        Args:
            user_prompt (str): User's query about which DataFrame they want to use
            
        Returns:
            str: Name of the selected DataFrame
        """
        # Create prompt template for DataFrame selection
        df_selection_template = PromptTemplate(
            input_variables=["dataframe_names", "user_prompt"],
            template="""
            Given the following DataFrame names: {dataframe_names}
            And this user prompt: {user_prompt}
            Which DataFrame would be most appropriate to use? 
            Return ONLY the exact name of the DataFrame, nothing else.
            """
        )
        
        # Create chain for DataFrame selection
        # df_selection_chain = llm(llm=self.llm, prompt=df_selection_template)
        df_selection_chain = df_selection_template | self.llm | StrOutputParser()

        # Get available DataFrame names
        df_names = list(self.dataframes.keys())
        
        # Run the chain
        selected_df = df_selection_chain.invoke({
            "dataframe_names": df_names,
            "user_prompt": user_prompt
        }).strip()
        
        return selected_df
    
    def execute_query(self, df_name: str, query: str) -> str:
        """
        Execute a query on the selected DataFrame
        
        Args:
            df_name (str): Name of the DataFrame to query
            query (str): User's query about the data
            
        Returns:
            str: Query results
        """
        if df_name not in self.dataframes:
            return f"Error: DataFrame '{df_name}' not found"
        
        # Create Pandas DataFrame agent
        agent = create_pandas_dataframe_agent(
            llm=self.llm,
            df=self.dataframes[df_name],
            verbose=True,
            agent_type=AgentType.OPENAI_FUNCTIONS,
            allow_dangerous_code=True
        )
        
        # Execute the query
        result = agent.run(query)
        return result
    
    def process_user_query(self, user_prompt: str) -> str:
        """
        Process a user query from start to finish
        
        Args:
            user_prompt (str): User's complete query
            
        Returns:
            str: Query results
        """
        try:
            # First, select the appropriate DataFrame
            selected_df = self.select_dataframe(user_prompt)
            
            # Then execute the query
            result = self.execute_query(selected_df, user_prompt)
            
            return result
        except Exception as e:
            return f"Error processing query: {str(e)}"

"""
# Example usage
if __name__ == "__main__":
    # Initialize with sample data
    sales_df = pd.DataFrame({
        'date': ['2024-01-01', '2024-01-02', '2024-01-03'],
        'sales': [100, 150, 200],
        'product': ['A', 'B', 'C']
    })
    
    inventory_df = pd.DataFrame({
        'product': ['A', 'B', 'C'],
        'quantity': [50, 75, 100],
        'price': [10, 20, 30]
    })
    
    # Initialize the system
    query_system = DataFrameQuerySystem("your-openai-api-key")
    
    # Add DataFrames
    query_system.add_dataframe("sales", sales_df)
    query_system.add_dataframe("inventory", inventory_df)
    
    # Example queries
    queries = [
        "What are the total sales for product A?",
        "What is the current inventory level for all products?",
        "Which product has the highest price?"
    ]
    
    for query in queries:
        print(f"\nQuery: {query}")
        result = query_system.process_user_query(query)
        print(f"Result: {result}")
"""
