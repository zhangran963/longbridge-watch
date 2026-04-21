"""
示例业务：模拟「每轮做点事 + 周期性心跳通知」。

新项目请复制本模块思路：
- 把「一轮要做的事」写在 run_cycle()（或拆成多个函数/类）
- 需要告警/汇报时调用 notify.broadcast(...)，不要直接写 HTTP
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field

from longrun_app.notifiers import NotificationPayload, NotificationService
from longrun_app.settings import Settings

logger = logging.getLogger(__name__)


@dataclass
class ExampleWorkerState:
    tick_index: int = 0
    last_duration_ms: float = 0.0


@dataclass
class ExampleWorker:
    """模板示例：可整体替换为你的业务类/模块。"""

    settings: Settings
    notify: NotificationService
    state: ExampleWorkerState = field(default_factory=ExampleWorkerState)

    def run_cycle(self) -> None:
        """每一轮主循环调用一次（与 POLL_INTERVAL_SECONDS 对齐）。"""
        t0 = time.perf_counter()
        self.state.tick_index += 1
        n = self.state.tick_index

        # ---- 示例：假装在工作（替换为你的 API 请求、筛选、写库等） ----
        logger.info("example tick n=%s", n)
        # ------------------------------------------------------------------

        self.state.last_duration_ms = (time.perf_counter() - t0) * 1000

        h = self.settings.heartbeat_every_n_ticks
        if h > 0 and n % h == 0:
            self.notify.broadcast(
                NotificationPayload(
                    title="Worker heartbeat",
                    body=f"tick={n}, last_cycle_ms={self.state.last_duration_ms:.1f}",
                ),
            )


def build_worker(settings: Settings, notify: NotificationService) -> ExampleWorker:
    """集中装配：主程序只调 build_worker，便于以后换实现或注入依赖。"""
    return ExampleWorker(settings=settings, notify=notify)
