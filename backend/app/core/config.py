from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://app:app@postgres:5432/app"
    database_test_url: str = "postgresql+asyncpg://app:app@postgres:5432/app_test"
    rabbitmq_url: str = "amqp://guest:guest@rabbitmq:5672/"
    secret_key: str = "changeme"

    # Derived: sync URL for Alembic
    @property
    def database_sync_url(self) -> str:
        return self.database_url.replace("+asyncpg", "")

    @property
    def database_test_sync_url(self) -> str:
        return self.database_test_url.replace("+asyncpg", "")


settings = Settings()
