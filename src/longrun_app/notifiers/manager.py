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
        self._notifiers = list(notifiers)

    @classmethod
    def from_settings(cls, settings: Settings) -> NotificationService:
        channels: list[Notifier] = []
        b = build_bark_notifier(settings.bark_device_key)
        if b is not None:
            channels.append(b)
        t = build_telegram_notifier(settings.telegram_bot_token, settings.telegram_chat_id)
        if t is not None:
            channels.append(t)
        if not channels:
            logger.info("notification: no channels configured (bark/telegram disabled)")
        else:
            logger.info("notification: enabled %s", [c.name for c in channels])
        return cls(channels)

    def broadcast(self, payload: NotificationPayload) -> None:
        for n in self._notifiers:
            try:
                n.send(payload)
            except Exception:
                logger.exception("notifier %s raised unexpectedly", getattr(n, "name", type(n)))
