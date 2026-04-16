from __future__ import annotations

from functools import lru_cache
from typing import Literal, Optional

from pydantic import AnyHttpUrl, BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ObservabilitySettings(BaseModel):
    sentry_dsn: Optional[AnyHttpUrl] = Field(default=None, alias="SENTRY_DSN")
    environment: Literal["dev", "staging", "prod"] = Field(default="dev", alias="ENVIRONMENT")


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False)

    database_url: AnyHttpUrl | str = Field(alias="DATABASE_URL")

    s3_endpoint_url: AnyHttpUrl = Field(alias="S3_ENDPOINT_URL")
    s3_access_key_id: SecretStr = Field(alias="S3_ACCESS_KEY_ID")
    s3_secret_access_key: SecretStr = Field(alias="S3_SECRET_ACCESS_KEY")
    s3_master_bucket: str = Field(alias="S3_MASTER_BUCKET")
    s3_temp_bucket: str = Field(alias="S3_TEMP_BUCKET")

    routerai_base_url: AnyHttpUrl = Field(default="https://routerai.ru/api/v1", alias="ROUTERAI_BASE_URL")
    routerai_api_key: SecretStr = Field(alias="ROUTERAI_API_KEY")
    routerai_timeout_seconds: int = Field(default=60, alias="ROUTERAI_TIMEOUT_SECONDS")
    routerai_retries: int = Field(default=3, alias="ROUTERAI_RETRIES")
    routerai_backoff_factor: float = Field(default=1.5, alias="ROUTERAI_BACKOFF_FACTOR")

    max_api_token: SecretStr = Field(alias="MAX_API_TOKEN")
    max_payment_webhook_secret: SecretStr = Field(alias="MAX_PAYMENT_WEBHOOK_SECRET")
    max_bot_public_url: AnyHttpUrl = Field(alias="MAX_BOT_PUBLIC_URL")
    tg_token: SecretStr = Field(alias="TG_TOKEN")
    max_payment_base_url: AnyHttpUrl = Field(alias="MAX_PAYMENT_BASE_URL")
    max_payment_api_key: SecretStr = Field(alias="MAX_PAYMENT_API_KEY")
    payment_webhook_host: str = Field(default="0.0.0.0", alias="PAYMENT_WEBHOOK_HOST")
    payment_webhook_port: int = Field(default=8081, alias="PAYMENT_WEBHOOK_PORT")

    ozon_base_url: AnyHttpUrl = Field(alias="OZON_BASE_URL")
    ozon_token: SecretStr = Field(alias="OZON_TOKEN")
    ozon_secret_key: SecretStr = Field(alias="OZON_SECRET_KEY")
    ozon_notification_key: SecretStr = Field(alias="OZON_NOTIFICATION_KEY")

    essential_shots: int = Field(default=6, alias="ESSENTIAL_SHOTS")
    essential_price_rub: int = Field(default=199, alias="ESSENTIAL_PRICE_RUB")
    pro_shots: int = Field(default=20, alias="PRO_SHOTS")
    pro_price_rub: int = Field(default=499, alias="PRO_PRICE_RUB")
    infinity_monthly_limit: int = Field(default=999, alias="INFINITY_MONTHLY_LIMIT")
    free_shot_watermark_text: str = Field(default="MAX AI BOT", alias="FREE_SHOT_WATERMARK_TEXT")
    referral_bonus_shots: int = Field(default=3, alias="REFERRAL_BONUS_SHOTS")

    observability: ObservabilitySettings = ObservabilitySettings()


@lru_cache
def get_settings() -> AppSettings:
    return AppSettings()