import os
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

class PgHelper:
    """Pg helper v2"""
    def __init__(self):
        self.connection_kwargs = {
            "autocommit": True,
            "prepare_threshold": 0,
        }

        self.pool = ConnectionPool(
            # Example configuration
            # conninfo=os.getenv(f'{os.getenv("environment")}-db-uri'),
            conninfo=os.getenv("DATABASE_URL"),
            min_size=1,
            max_size=10,
            kwargs=self.connection_kwargs)
        
        self.checkpointer = PostgresSaver(self.pool)
        
        self.checkpointer.setup()

checkpointer = PgHelper().checkpointer
