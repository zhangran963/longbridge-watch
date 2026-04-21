from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class NotificationPayload:
    """统一消息体：各渠道自行映射标题/正文。"""

    title: str
    body: str


@runtime_checkable
class Notifier(Protocol):
    """通知渠道抽象：实现类负责自己的 HTTP/鉴权/错误处理。"""

    name: str

    def send(self, payload: NotificationPayload) -> None:
        """发送一条通知；失败应记录日志且不向外抛（由调用方策略决定）。"""
