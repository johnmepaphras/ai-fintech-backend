from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import Field, HttpUrl, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Get the directory where config.py is, then get its parent (the project root)
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=True)

class DatabaseSettings(BaseSettings):
    url: PostgresDsn = Field(..., validation_alias="DATABASE_URL")
    host: str = Field("localhost", validation_alias="POSTGRES_HOST")
    port: int = Field(5432, validation_alias="POSTGRES_PORT")
    db: str = Field(..., validation_alias="POSTGRES_DB")
    user: str = Field(..., validation_alias="POSTGRES_USER")
    password: SecretStr = Field(..., validation_alias="POSTGRES_PASSWORD")

class AzureSettings(BaseSettings):
    queue_connection: str = Field(..., validation_alias="AZURE_QUEUE_STORAGE_CONNECTION_STRING")
    app_config_connection: str = Field(..., validation_alias="AZURE_APP_CONFIG_CONNECTION_STRING")
    client_id: str = Field(..., validation_alias="AZURE_CLIENT_ID")
    client_secret: SecretStr = Field(..., validation_alias="AZURE_CLIENT_SECRET")
    tenant_id: str = Field(..., validation_alias="AZURE_TENANT_ID")
    subscription_id: str = Field(..., validation_alias="AZURE_SUBSCRIPTION_ID")
    key_vault_uri: HttpUrl = Field(..., validation_alias="AZURE_KEY_VAULT_URI")
    key_vault_name: str = Field(..., validation_alias="AZURE_KEY_VAULT_NAME")

class AzureOpenAISettings(BaseSettings):
    api_key: str = Field(..., validation_alias='AZURE_OPENAI_API_KEY')
    endpoint: str = Field(..., validation_alias='AZURE_OPENAI_ENDPOINT')
    deployment: str = Field(..., validation_alias='AZURE_DEPLOYMENT')

class OpenAISettings(BaseSettings):
    api_version: str = Field("2023-05-15", validation_alias="OPENAI_API_VERSION")
    endpoint: HttpUrl = Field(..., validation_alias="AZURE_OPENAI_ENDPOINT")
    api_key: SecretStr = Field(..., validation_alias="AZURE_OPENAI_API_KEY")
    deployment_name: str = Field(..., validation_alias="AZURE_OPENAI_DEPLOYMENT_NAME")
    
    # Embeddings specific
    embeddings_endpoint: HttpUrl = Field(..., validation_alias="AZURE_EMBEDDINGS_OPENAI_ENDPOINT")
    embeddings_deployment: str = Field(..., validation_alias="AZURE_EMBEDDINGS_DEPLOYMENT_NAME")
    embeddings_key: SecretStr = Field(..., validation_alias="AZURE_EMBEDDINGS_OPENAI_API_KEY")
    embeddings_model: str = Field("text-embedding-3-small", validation_alias="EMBEDDINGS_MODEL")

class OpenRouterSettings(BaseSettings):
    model: str = Field(..., validation_alias="OPENROUTER_MODEL")
    temp: float = Field(..., validation_alias="TEMPERATURE")
    base_url: str = Field(..., validation_alias="OPENROUTER_BASE_URL")
    api_key: str = Field(..., validation_alias="OPENROUTER_API_KEY")

class GeminiSettings(BaseSettings):
    api_key: str = Field(..., validation_alias="GOOGLE_API_KEY")

class Settings(BaseSettings):
    # App General
    host: str = "0.0.0.0"
    port: int = Field(..., validation_alias="PORT")
    environment: Literal["dev", "prod"] = "dev"

    # Nested Models
    db: DatabaseSettings = DatabaseSettings()
    # azure: AzureSettings = AzureSettings()
    # openai: OpenAISettings = OpenAISettings()
    openrouter: OpenRouterSettings = OpenRouterSettings()
    azure_openai: AzureOpenAISettings = AzureOpenAISettings()
    gemini: GeminiSettings = GeminiSettings()

    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra='ignore',
    )

    # @classmethod
    # def settings_customise_sources(
    #     cls,
    #     settings_cls: Type[BaseSettings],
    #     init_settings: PydanticBaseSettingsSource,
    #     env_settings: PydanticBaseSettingsSource,
    #     dotenv_settings: PydanticBaseSettingsSource,
    #     file_secret_settings: PydanticBaseSettingsSource,
    # ) -> Tuple[PydanticBaseSettingsSource, ...]:
    #     # We place dotenv_settings FIRST so it overrides system env_settings
    #     return dotenv_settings, env_settings, init_settings

settings = Settings()
