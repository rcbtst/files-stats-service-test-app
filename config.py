import uuid

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    DB_FILEPATH: str = "data.db"
    DB_DRIVER: str = "sqlite+aiosqlite"

    FILES_API_BASE_URL: str = "http://91.199.149.128:18001/"
    FILES_API_CANDIDATE_ID: str = str(uuid.getnode())
    FILES_API_MAX_DOWNLOAD_CHUNK_SIZE: int = 3
    FILES_API_RATELIMITER_MAX_RATE: int = 1
    FILES_API_RATELIMITER_TIME_PERIOD: int = 1
    FILES_API_RETRIES: int = 3

    def build_db_url(self) -> str:
        return f"{self.DB_DRIVER}:///{self.DB_FILEPATH}"


settings = Settings()
