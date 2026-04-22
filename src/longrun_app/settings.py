"""
应用配置：与代码分离，优先来自环境变量（及可选的 .env 文件）。

字段名即环境变量名的大写形式（pydantic-settings 默认），例如 poll_interval_seconds -> POLL_INTERVAL_SECONDS。
"""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """集中配置：新项目在此加字段，并同步 .env.example 与 README。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        # 允许 .env 里出现未在模型中声明的键，避免无关变量导致启动失败
        extra="ignore",
    )

    # --- 运行时通用 ---
    poll_interval_seconds: float = Field(default=30.0, ge=0.5, description="主循环间隔（秒）")
    log_json: bool = Field(default=False, description="是否以 JSON 行输出日志")

    # --- 示例业务用（可删或改名，与 worker 对齐） ---
    heartbeat_every_n_ticks: int = Field(
        default=10,
        ge=0,
        description="示例业务每 N 次 tick 发一次通知；0 关闭",
    )

    # --- 通知渠道（留空则对应渠道不启用）---
    bark_device_key: str | None = Field(default=None, description="Bark device key，空则禁用")
    telegram_bot_token: str | None = Field(default=None, description="Telegram Bot Token")
    telegram_chat_id: str | None = Field(default=None, description="Telegram chat_id")
    longbridge_app_key: str | None = Field(
        default=None,
        description="长桥 OpenAPI App Key（环境变量 LONGBRIDGE_APP_KEY）",
    )
    longbridge_app_secret: str | None = Field(
        default=None,
        description="长桥 OpenAPI App Secret（环境变量 LONGBRIDGE_APP_SECRET）",
    )
    longbridge_access_token: str | None = Field(
        default=None,
        description="长桥 OpenAPI Access Token（环境变量 LONGBRIDGE_ACCESS_TOKEN）",
    )

    def longbridge_api_credentials(self) -> tuple[str, str, str]:
        """
        返回已 strip 的长桥三件套；任一项缺失则抛 ValueError（便于在装配层转为 RuntimeError）。
        """
        key = (self.longbridge_app_key or "").strip()
        secret = (self.longbridge_app_secret or "").strip()
        token = (self.longbridge_access_token or "").strip()
        missing = [
            name
            for name, val in (
                ("LONGBRIDGE_APP_KEY", key),
                ("LONGBRIDGE_APP_SECRET", secret),
                ("LONGBRIDGE_ACCESS_TOKEN", token),
            )
            if not val
        ]
        if missing:
            raise ValueError(
                f"missing longbridge credentials: {', '.join(missing)}"
            )
        return key, secret, token