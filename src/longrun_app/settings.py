from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中配置：新项目在此加字段，并同步 .env.example 与 README。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    poll_interval_seconds: float = Field(default=30.0, ge=0.5, description="主循环间隔（秒）")
    log_json: bool = Field(default=False, description="是否以 JSON 行输出日志")

    heartbeat_every_n_ticks: int = Field(
        default=10,
        ge=0,
        description="示例业务每 N 次 tick 发一次通知；0 关闭",
    )

    bark_device_key: str | None = Field(default=None, description="Bark device key，空则禁用")
    telegram_bot_token: str | None = Field(default=None, description="Telegram Bot Token")
    telegram_chat_id: str | None = Field(default=None, description="Telegram chat_id")
