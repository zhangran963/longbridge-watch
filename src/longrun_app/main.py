"""
进程入口：负责日志、信号、主循环调度。

业务逻辑放在 worker 模块；本文件尽量保持「编排」角色，新项目一般只需改 worker/settings。
"""

from __future__ import annotations

import logging
import time

from longrun_app.cli import parse_args
from longrun_app.logging_setup import setup_logging
from longrun_app.notifiers import NotificationService
from longrun_app.settings import Settings
from longrun_app.signals import install_signal_handlers, should_stop
from longrun_app.worker import build_worker


logger = logging.getLogger(__name__)

# 非阻塞sellp; 可最多睡眠0.25秒，同时检查是否需要停止
def _interruptible_sleep(seconds: float) -> None:
    """分段 sleep，便于在间隔内响应 SIGTERM/SIGINT（避免一次 sleep 整段阻塞）。"""
    end = time.monotonic() + seconds
    while time.monotonic() < end and not should_stop():
        time.sleep(min(0.25, end - time.monotonic()))


def main() -> None:
    install_signal_handlers()

    # 1) 配置：环境变量 / .env 覆盖默认值
    settings = Settings()
    setup_logging(use_json=settings.log_json)

    # 2) 命令行（与入口同进程，便于测试/调试时注入 sys.argv）
    args = parse_args()

    # 3) 通知与业务实例（装配集中在 worker.build_worker）
    notify = NotificationService.from_settings(settings)
    worker = build_worker(settings, args, notify)

    # 4) 主循环：单轮异常不退出进程，由外层继续下一轮（常驻服务常见策略）
    while not should_stop():
        try:
            worker.run_cycle()
            logger.info("run_cycle执行结束")
        except Exception:
            logger.exception("run_cycle执行失败")
        if worker.run_once:
            break
        _interruptible_sleep(settings.poll_interval_seconds)

    logger.info("main流程结束")


if __name__ == "__main__":
    main()
