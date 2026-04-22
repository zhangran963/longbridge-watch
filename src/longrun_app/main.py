"""
进程入口：负责日志、信号、主循环调度。

业务逻辑放在 worker 模块；本文件尽量保持「编排」角色，新项目一般只需改 worker/settings。
"""

from __future__ import annotations

import logging
import time

from longrun_app.logging_setup import setup_logging
from longrun_app.notifiers import NotificationService
from longrun_app.settings import Settings
from longrun_app.signals import install_signal_handlers, should_stop
from longrun_app.worker import build_worker

logger = logging.getLogger(__name__)


def _interruptible_sleep(seconds: float) -> None:
    """分段 sleep，便于在间隔内响应 SIGTERM/SIGINT（避免一次 sleep 整段阻塞）。"""
    end = time.monotonic() + seconds
    while time.monotonic() < end and not should_stop():
        time.sleep(min(0.25, end - time.monotonic()))


def main() -> None:
    # 1) 配置：环境变量 / .env 覆盖默认值
    settings = Settings()
    setup_logging(use_json=settings.log_json)
    install_signal_handlers()

    # 2) 通知与业务实例（装配集中放在 worker.build_worker，便于替换实现）
    notify = NotificationService.from_settings(settings)
    worker = build_worker(settings, notify)

    logger.info(
        "longrun-worker started poll_interval_seconds=%s",
        settings.poll_interval_seconds,
    )

    # 3) 主循环：单轮异常不退出进程，由外层继续下一轮（常驻服务常见策略）
    while not should_stop():
        try:
            worker.run_cycle()
        except Exception:
            logger.exception("run_cycle failed")
        _interruptible_sleep(settings.poll_interval_seconds)

    logger.info("shutdown complete")


if __name__ == "__main__":
    main()
