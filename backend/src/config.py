from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    environment: str = "development"
    log_level: str = "INFO"
    aws_region: str = "us-east-1"
    auth_mode: str = "mock"
    mock_jwt_secret: str = "local-dev-secret-do-not-use-in-prod"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "support"
    postgres_user: str = "app"
    postgres_password: str = "local-dev-only"
    database_url: str | None = None

    opensearch_host: str = "localhost"
    opensearch_port: int = 9200
    opensearch_use_ssl: bool = False
    opensearch_index_name: str = "support-knowledge-index"

    s3_documents_bucket: str = ""
    sqs_document_queue_url: str = ""
    sqs_document_dlq_url: str = ""

    aws_bearer_token_bedrock: str = ""
    bedrock_mantle_model: str = "openai.gpt-oss-120b"
    bedrock_mantle_model_id: str = "openai.gpt-oss-120b"
    bedrock_embedding_model_id: str = "amazon.titan-embed-text-v2:0"
    bedrock_embedding_dimensions: int = Field(default=1024, ge=1)

    def resolved_database_url(self) -> str:
        return self.database_url or (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
