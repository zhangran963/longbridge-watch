import signal
import threading

_stop = threading.Event()


def install_signal_handlers() -> None:
    def _handle(signum: int, frame: object | None) -> None:
        _stop.set()

    signal.signal(signal.SIGTERM, _handle)
    signal.signal(signal.SIGINT, _handle)


def should_stop() -> bool:
    return _stop.is_set()


def clear_stop_for_tests() -> None:
    """仅测试用：重置停止标志。"""
    _stop.clear()
