import os
import logging
from psycopg_pool import ConnectionPool

from app.utils.error_handler import check_value
logger = logging.getLogger(__name__)

class DBHelper:
    def __init__(self, db_uri: str= None) -> None:
        if(not db_uri):
            self.db_uri = os.getenv(f'{os.getenv("environment")}-db-uri')
        else:
            self.db_uri = db_uri
        check_value(self.db_uri)

        self.pool = ConnectionPool(
            conninfo=self.db_uri,
            min_size=1,
            max_size=5,
        )
    
    def get_pool(self):
        """returns db-pool"""
        return self.pool



# db_uri = 'postgresql://postgre:Slikk123@dev-slikk.postgres.database.azure.com:5432/postgres'
dbpool = DBHelper().get_pool()

def get_persona_id(persona: str):
    query = """
    SELECT * FROM pod.user_persona WHERE name = %s AND category = %s
    """
    with dbpool.getconn() as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(query, (persona, 'presignup'))
                user_persona = cur.fetchone()
                if user_persona is not None:
                    column_names = [desc[0] for desc in cur.description]
                    user_persona_dict = dict(zip(column_names, user_persona))
                    return user_persona_dict
                return None
            except Exception as e:
                print(f"Error reading user: {e}")
            finally:
                dbpool.putconn(conn)
