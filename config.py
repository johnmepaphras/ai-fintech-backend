# config.py
import os
from dataclasses import dataclass
from typing import List

from dotenv import load_dotenv
load_dotenv(override=True)

@dataclass
class DatabaseConfig:
    """PostgreSQL database configuration"""
    host: str = os.getenv('POSTGRES_HOST', 'localhost')
    port: int = int(os.getenv('POSTGRES_PORT', '5432'))
    database: str = os.getenv('POSTGRES_DB', 'analytics_db')
    user: str = os.getenv('POSTGRES_USER', 'postgres')
    password: str = os.getenv('POSTGRES_PASSWORD', 'postgres')
    
    def get_connection_string(self) -> str:
        """Get PostgreSQL connection string"""
        DB_CONN_STR = f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
        print('DB_CONN_STR = ', DB_CONN_STR)
        return DB_CONN_STR
    
    def get_connection_params(self) -> dict:
        """Get connection parameters as dictionary"""
        return {
            'host': self.host,
            'port': self.port,
            'database': self.database,
            'user': self.user,
            'password': self.password
        }

@dataclass
class DataSourceConfig:
    """Configuration for data sources"""
    data_directory: str = os.getenv('DATA_DIRECTORY', './data')
    supported_formats: List[str] = None
    
    def __post_init__(self):
        if self.supported_formats is None:
            self.supported_formats = ['.xlsx', '.xls', '.csv', '.json', '.parquet']

# Create global config instances
DB_CONFIG = DatabaseConfig()
DATA_CONFIG = DataSourceConfig()
