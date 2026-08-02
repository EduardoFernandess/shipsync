from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    env: str = "local"
    debug: bool = True
    secret_key: str = "dev-only-change-me-in-production-32chars"
    database_url: str = "postgresql+psycopg://shipsync:shipsync@127.0.0.1:5434/shipsync"
    redis_url: str = "redis://127.0.0.1:6381/0"
    celery_broker_url: str = "amqp://shipsync:shipsync@127.0.0.1:5672//"
    celery_result_backend: str = "redis://127.0.0.1:6381/1"
    payment_mode: str = "mock"
    shipping_mode: str = "mock"
    payment_fail_sku: str = "FAIL-PAY"


@lru_cache
def get_settings() -> Settings:
    return Settings()
