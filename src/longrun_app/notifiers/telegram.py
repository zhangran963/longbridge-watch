from __future__ import annotations

import logging

import httpx

from longrun_app.notifiers.base import NotificationPayload, Notifier

logger = logging.getLogger(__name__)


class TelegramNotifier:
    """Telegram Bot sendMessage API。"""

    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str, *, timeout_seconds: float = 15.0) -> None:
        self._url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        self._chat_id = chat_id
        self._timeout = timeout_seconds

    def send(self, payload: NotificationPayload) -> None:
        text = f"<b>{_escape_html(payload.title)}</b>\n{_escape_html(payload.body)}"
        data = {"chat_id": self._chat_id, "text": text, "parse_mode": "HTML"}
        try:
            with httpx.Client(timeout=self._timeout) as client:
                r = client.post(self._url, json=data)
                r.raise_for_status()
        except Exception:
            logger.exception("telegram send failed title=%s", payload.title)


def _escape_html(s: str) -> str:
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def build_telegram_notifier(bot_token: str | None, chat_id: str | None) -> Notifier | None:
    if not bot_token or not bot_token.strip():
        return None
    if not chat_id or not str(chat_id).strip():
        return None
    return TelegramNotifier(bot_token.strip(), str(chat_id).strip())
