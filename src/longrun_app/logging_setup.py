import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any

_BASE_LOG_RECORD_FIELDS = {
    "args",
    "asctime",
    "created",
    "exc_info",
    "exc_text",
    "filename",
    "funcName",
    "levelname",
    "levelno",
    "lineno",
    "module",
    "msecs",
    "message",
    "msg",
    "name",
    "pathname",
    "process",
    "processName",
    "relativeCreated",
    "stack_info",
    "thread",
    "threadName",
}


class JsonLineFormatter(logging.Formatter):
    """一行一条 JSON，便于 journal / 采集系统解析。"""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            # "level": record.levelname,
            # "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        # 将 logger.extra 里传入的业务字段一并写入 JSON，便于后续 rg/jq 精确过滤。
        for key, value in record.__dict__.items():
            if key in _BASE_LOG_RECORD_FIELDS or key.startswith("_"):
                continue
            payload[key] = value
        return json.dumps(payload, ensure_ascii=False)

# 设置日志记录器
# *️⃣: 不能是位置参数, 关键字参数（use_json=...）可读性高，不容易传错位;
def setup_logging(*, use_json: bool) -> None:
    root = logging.getLogger()
    root.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    if use_json:
        # 适合机器解析
        handler.setFormatter(JsonLineFormatter())
    else:
        # 适合人阅读
        handler.setFormatter(
            logging.Formatter("\n=====%(funcName)s [%(levelname)s]===== \n %(message)s"),
        )
    root.addHandler(handler)
    root.setLevel(logging.INFO)
