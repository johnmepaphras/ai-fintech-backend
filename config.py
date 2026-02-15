from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Azure
    AZURE_QUEUE_STORAGE_CONNECTION_STRING: str
    AZURE_APP_CONFIG_CONNECTION_STRING: str
    AZURE_CLIENT_ID: str
    AZURE_CLIENT_SECRET: str
    AZURE_TENANT_ID: str
    AZURE_SUBSCRIPTION_ID: str
    AZURE_KEY_VAULT_URI: str
    AZURE_KEY_VAULT_NAME: str
    blob_path: str = 'slikk-analytics'

    # Database
    DATABASE_URL: str
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "audit_db"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str
    
    # OpenAI
    # OPENAI_API_KEY: str
    OPENAI_API_VERSION: str
    AZURE_OPENAI_ENDPOINT: str
    AZURE_OPENAI_API_KEY: str
    AZURE_OPENAI_DEPLOYMENT_NAME: str
    AZURE_OPENAI_API_VERSION: str

    # JWT
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    
    # Application
    APP_NAME: str = "Slikk Internal Audit AI System"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    
    # File Upload
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_SIZE: int = 52428800
    
    # Vector Database
    PGVECTOR_COLLECTION: str = "audit_knowledge"
    
    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
