from typing import Literal
from urllib.parse import quote

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from the environment and .env."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Credentials
    google_api_key: str = ""

    # Google models: the Gemini API (key) or Vertex AI (service account).
    google_backend: Literal["api_key", "vertex"] = "api_key"
    gcp_project: str = ""
    gcp_location: str = "global"

    # LLM
    llm_provider: str = "google_genai"
    llm_model: str = "gemini-3.8-flash"

    router_model: str = "gemini-2.5-flash"

    llm_thinking_budget: int = 0

    # Agent persona
    agent_name: str = "parley"
    dataset_description: str = "NYC yellow-taxi trips"

    # Embeddings / RAG
    embeddings_provider: str = "google"
    embeddings_model_google: str = "models/gemini-embedding-001"
    embeddings_model_hf: str = "sentence-transformers/all-MiniLM-L6-v2"
    docs_dir: str = "data/docs"
    chroma_dir: str = "data/chroma"
    chroma_collection: str = "tlc_docs"
    # Vector store
    chroma_mode: str = "local"
    chroma_host: str = "localhost"
    chroma_port: int = 8000
    chunk_size: int = 1000
    chunk_overlap: int = 150
    retrieval_k: int = 4

    # Query engine
    engine: str = "duckdb"
    parquet_path: str = "data/yellow_tripdata_2024-01.parquet"

    # Custom datasets
    allow_custom_datasets: bool = True
    max_custom_catalogs: int = 32
    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8123
    clickhouse_user: str = "default"
    clickhouse_password: str = ""
    clickhouse_database: str = "default"
    clickhouse_table: str = "trips"

    # Guardrails
    max_limit: int = 1000
    max_question_length: int = 500

    # Slack
    slack_bot_token: str = ""
    slack_app_token: str = ""
    slack_show_sql: bool = True
    slack_spinner: str = ":hourglass_flowing_sand:"

    # API
    cors_allow_origins: str = "*"
    api_key: str = ""

    # Conversation memory
    database_url: str = ""
    database_url_direct: str = ""
    sqlite_path: str = "data/parley.sqlite"

    # Postgres parts (used when database_url is empty)
    postgres_host: str = ""
    postgres_port: int = 5432
    postgres_db: str = ""
    postgres_user: str = ""
    postgres_password: str = ""
    postgres_sslmode: str = "require"

    @property
    def migration_url(self) -> str:
        """URL Alembic uses: the direct connection when one is configured."""
        return self.database_url_direct or self.database_url

    @model_validator(mode="after")
    def assemble_database_url(self) -> "Settings":
        """Build database_url from the Postgres parts when it isn't set."""
        if not self.database_url and self.postgres_host and self.postgres_password:
            user = quote(self.postgres_user)
            password = quote(self.postgres_password)
            self.database_url = (
                f"postgresql://{user}:{password}@{self.postgres_host}"
                f":{self.postgres_port}/{self.postgres_db}"
                f"?sslmode={self.postgres_sslmode}"
            )
        return self

    @model_validator(mode="after")
    def check_vertex_project(self) -> "Settings":
        """Vertex AI cannot run without a GCP project."""
        if self.google_backend == "vertex" and not self.gcp_project:
            raise ValueError("GOOGLE_BACKEND=vertex requires GCP_PROJECT.")
        return self


settings = Settings()
