import signal
import threading

_stop = threading.Event()

# 注册信号处理函数
def install_signal_handlers() -> None:
    def _handle(signum: int, frame: object | None) -> None:
        # 调用.set()即变成true
        _stop.set()

    # 常见于 docker stop、systemctl stop
    signal.signal(signal.SIGTERM, _handle)
    # 通常是Ctrl+C
    signal.signal(signal.SIGINT, _handle)


# 检查是否需要停止
def should_stop() -> bool:
    return _stop.is_set()


def clear_stop_for_tests() -> None:
    """仅测试用：重置停止标志。"""
    _stop.clear()
