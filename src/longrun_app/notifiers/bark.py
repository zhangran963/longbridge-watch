from __future__ import annotations

import logging

import httpx

from longrun_app.notifiers.base import NotificationPayload, Notifier

logger = logging.getLogger(__name__)

BARK_PUSH_URL = "https://api.day.app/push"


class BarkNotifier:
    """Bark 推送：https://bark.day.app/ 使用官方 JSON 接口，避免 URL 编码问题。"""

    name = "bark"

    def __init__(self, device_key: str, *, timeout_seconds: float = 10.0) -> None:
        self._device_key = device_key
        self._timeout = timeout_seconds

    def send(self, payload: NotificationPayload) -> None:
        body = {
            "device_key": self._device_key,
            "title": payload.title,
            "body": payload.body,
        }
        try:
            with httpx.Client(timeout=self._timeout) as client:
                r = client.post(BARK_PUSH_URL, json=body)
                r.raise_for_status()
        except Exception:
            logger.exception("bark send failed title=%s", payload.title)


def build_bark_notifier(device_key: str | None) -> Notifier | None:
    if not device_key or not device_key.strip():
        return None
    return BarkNotifier(device_key.strip())
