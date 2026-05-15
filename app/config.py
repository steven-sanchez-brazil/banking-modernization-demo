from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # PostgreSQL (external, existing DB)
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="bancademo")
    postgres_user: str = Field(default="postgres")
    postgres_password: str = Field(default="")
    postgres_schema: str = Field(default="public")

    # Application
    app_port: int = Field(default=8000)
    log_level: str = Field(default="INFO")

    # Auth (demo only)
    demo_auth_token: str = Field(default="demo-token-local")

    # Timeouts (ms)
    core_timeout_ms: int = Field(default=800)
    global_timeout_ms: int = Field(default=1500)

    # OpenTelemetry
    otel_service_name: str = Field(default="banco-demo")
    otel_exporter: str = Field(default="console")

    @property
    def conninfo(self) -> str:
        return (
            f"host={self.postgres_host} "
            f"port={self.postgres_port} "
            f"dbname={self.postgres_db} "
            f"user={self.postgres_user} "
            f"password={self.postgres_password} "
            f"options=-c search_path={self.postgres_schema}"
        )

    @property
    def global_timeout_s(self) -> float:
        return self.global_timeout_ms / 1000.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
