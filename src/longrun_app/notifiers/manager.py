from __future__ import annotations

import logging
from typing import Sequence

from longrun_app.notifiers.base import NotificationPayload, Notifier
from longrun_app.notifiers.bark import build_bark_notifier
from longrun_app.notifiers.telegram import build_telegram_notifier
from longrun_app.settings import Settings

logger = logging.getLogger(__name__)


class NotificationService:
    """组合多个 Notifier：业务只依赖本类，不直接碰 Bark/Telegram。"""

    def __init__(self, notifiers: Sequence[Notifier]) -> None:
        # 通知对象列表
        self._notifiers = list[Notifier](notifiers)

    @classmethod
    def from_settings(cls, settings: Settings) -> NotificationService:
        channels: list[Notifier] = []
        # bark通知对象
        b = build_bark_notifier(settings.bark_device_key)
        if b is not None:
            channels.append(b)
        # telegram通知对象
        t = build_telegram_notifier(settings.telegram_bot_token, settings.telegram_chat_id)
        if t is not None:
            channels.append(t)
        if not channels:
            logger.info("通知未启用")
        return cls(channels)

    def broadcast(self, payload: NotificationPayload) -> None:
        for n in self._notifiers:
            try:
                n.send(payload)
            except Exception:
                logger.exception("notifier %s raised unexpectedly", getattr(n, "name", type(n)))
