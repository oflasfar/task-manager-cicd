from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Read from environment variables; the app refuses to start if one is missing."""

    database_url: str


settings = Settings()
