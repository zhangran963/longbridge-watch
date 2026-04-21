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
    end = time.monotonic() + seconds
    while time.monotonic() < end and not should_stop():
        time.sleep(min(0.25, end - time.monotonic()))


def main() -> None:
    settings = Settings()
    setup_logging(use_json=settings.log_json)
    install_signal_handlers()

    notify = NotificationService.from_settings(settings)
    worker = build_worker(settings, notify)

    logger.info(
        "longrun-worker started poll_interval_seconds=%s",
        settings.poll_interval_seconds,
    )

    while not should_stop():
        try:
            worker.run_cycle()
        except Exception:
            logger.exception("run_cycle failed")
        _interruptible_sleep(settings.poll_interval_seconds)

    logger.info("shutdown complete")


if __name__ == "__main__":
    main()
