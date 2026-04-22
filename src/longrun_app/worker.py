"""
业务骨架：每一轮「该做什么」写在这里；main 只负责循环与异常隔离。

约定：
- 把「一轮要做的事」放在 run_cycle()（复杂时可拆私有方法或子模块）。
- 需要推送时用 notify.broadcast(NotificationPayload(...))，不要直接请求 Bark/Telegram URL。
- 若替换 ExampleWorker，请保留 build_worker(settings, notify) 作为装配入口，并在 main 中对接（或同步改 main）。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from longbridge.openapi import Config, QuoteContext


import logging
import time
from dataclasses import dataclass, field

from longrun_app.notifiers import NotificationPayload, NotificationService
from longrun_app.settings import Settings

logger = logging.getLogger(__name__)


@dataclass
class ExampleWorkerState:
    """跨轮次状态：进程内内存；需要持久化请改数据库/文件并在 run_cycle 里读写。"""

    tick_index: int = 0
    last_duration_ms: float = 0.0


@dataclass
class ExampleWorker:
    """模板示例 Worker：新项目可改名为 XxxWorker 或拆成多类，由 build_worker 返回。"""

    settings: Settings
    notify: NotificationService
    state: ExampleWorkerState = field(default_factory=ExampleWorkerState)

    def run_cycle(self) -> None:
        """
        主循环每轮调用一次；执行时间应尽量可控，避免阻塞信号处理过久。
        与 settings.poll_interval_seconds 配合：本轮结束后再进入间隔 sleep。
        """
        t0 = time.perf_counter()
        self.state.tick_index += 1
        n = self.state.tick_index

        # ---- 示例：假装在工作（替换为你的 API 请求、筛选、写库等） ----
        logger.info("example tick n=%s", n)

        deal_screen_decliners()
        # ------------------------------------------------------------------

        self.state.last_duration_ms = (time.perf_counter() - t0) * 1000

        # 示例：按配置间隔发心跳，演示 NotificationService 用法
        h = self.settings.heartbeat_every_n_ticks
        if h > 0 and n % h == 0:
            self.notify.broadcast(
                NotificationPayload(
                    title="Worker heartbeat",
                    body=f"tick={n}, last_cycle_ms={self.state.last_duration_ms:.1f}",
                ),
            )


def build_worker(settings: Settings, notify: NotificationService) -> ExampleWorker:
    """
    装配 Worker：main 只依赖此函数，便于单测 mock 或换成别的实现类。
    若引入数据库连接、HTTP 客户端等长生命周期对象，建议在此创建并注入 Worker。
    """
    return ExampleWorker(settings=settings, notify=notify)



# 美东时区。datetime.now(US_EASTERN) 得到的是「当前时刻换算成纽约几点」，
# 这样无论脚本跑在 Mac 还是 Oracle 中国/美国机房，判断「美股盘前/盘中」都一致。
US_EASTERN = ZoneInfo("America/New_York")


@dataclass
class Hit:
    """满足跌幅条件的一条输出：属于哪个分类、代码、最新价、涨跌幅。"""

    category: str
    order: int  # 分类在 JSON 里出现的先后顺序，用于排序
    symbol: str
    last_price: str
    change_pct: float
    timestamp_et: str

# 解析命令行参数
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="筛选美股盘前盘中下跌超过阈值的股票"
    )
    parser.add_argument(
        "--watchlist",
        default="watchlist.json",
        help="指定标的池文件",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=-3.0,
        help="下跌超过阈值",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=10,
        help="刷新间隔秒数",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="单次运行并退出",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="每个周期打印一个原始报价对象以进行现场验证",
    )
    parser.add_argument(
        "--debug-symbol",
        default="",
        help="打印一个符号的详细计算字段，例如NEM.US",
    )
    return parser.parse_args()


def load_watchlist(path: str) -> tuple[list[str], dict[str, list[str]], dict[str, int]]:
    """
    读取 watchlist.json。

    约定格式：顶层是一个 JSON 对象，键是分类名，值是该分类下的代码列表，例如：
      { "core": ["AAPL.US", ...], "metal": ["NEM.US", ...] }

    返回值（三个一起用）：
      symbols —— 去重后的代码列表，顺序大致保持「先出现的分类、分类内顺序」；
      symbol_to_category —— 某代码出现在哪些分类里（同一代码可出现在多分类）；
      category_order —— 每个分类在文件里第几个出现，用于后面排序输出。
    """
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or not data:
        raise ValueError("watchlist must be a non-empty JSON object of category -> symbol list")

    flat_symbols: list[str] = []
    category_order: dict[str, int] = {}
    symbol_to_category: dict[str, list[str]] = {}

    # enumerate 同时得到下标 idx 和 (分类名, 该分类下的列表)。
    for idx, (category, symbols) in enumerate(data.items()):
        if not isinstance(symbols, list):
            raise ValueError(f"category '{category}' must map to a list of symbols")
        category_order[category] = idx
        for raw in symbols:
            if not isinstance(raw, str):
                raise ValueError(f"symbol under '{category}' must be string, got: {raw!r}")
            symbol = raw.strip().upper()
            if not symbol.endswith(".US"):
                raise ValueError(f"only US symbols are allowed, got: {symbol}")
            flat_symbols.append(symbol)
            # setdefault：若 symbol 还没有键，先设为 []，再 append 分类名。
            symbol_to_category.setdefault(symbol, []).append(category)

    # dict.fromkeys 在保持插入顺序的前提下去重（Python 3.7+ 字典有序）。
    deduped_symbols = list(dict.fromkeys(flat_symbols))
    return deduped_symbols, symbol_to_category, category_order


def get_attr_or_key(obj, *names):
    """
    从「行情对象」里按多个可能的名字取字段。

    为什么需要这个：SDK 返回的每条行情可能是带属性的对象（不是普通 dict），
    字段名也可能因版本略有差异，所以逐个名字尝试：先 getattr，再按 dict 取值。
    """
    for name in names:
        if hasattr(obj, name):
            value = getattr(obj, name)
            if value is not None:
                return value
        if isinstance(obj, dict) and name in obj and obj[name] is not None:
            return obj[name]
    return None


def to_float(value) -> float | None:
    """安全转成浮点数；无法转换时返回 None，避免程序崩溃。"""
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def normalize_change_pct(quote_obj) -> float | None:
    """
    若 API 直接给出涨跌幅字段，则解析成「百分比数字」。

    例如：有的接口返回 -3.5 表示 -3.5%；有的返回 -0.035 表示 -3.5%（小数形式），
    后者落在 [-1, 1] 区间内，这里乘以 100 转成百分比。
    """
    raw = get_attr_or_key(
        quote_obj,
        "change_rate",
        "change_percent",
        "change_ratio",
        "percent_change",
        "pct_change",
    )
    val = to_float(raw)
    if val is None:
        return None
    if -1.0 <= val <= 1.0:
        return val * 100.0
    return val


def compute_change_pct_fallback(quote_obj) -> float | None:
    """
    当接口没给涨跌幅字段时的后备算法：用最新价相对昨收计算。

    公式：(最新价 - 昨收) / 昨收 * 100
    这与很多行情里展示的「相对昨收涨跌幅」一致（具体是否含盘前逻辑以 App 为准）。
    """
    last_done = to_float(get_attr_or_key(quote_obj, "last_done", "latest_price", "price"))
    prev_close = to_float(get_attr_or_key(quote_obj, "prev_close", "previous_close"))
    if last_done is None or prev_close is None or prev_close == 0:
        return None
    return (last_done - prev_close) / prev_close * 100.0


def get_change_pct(quote_obj) -> float | None:
    """优先用 API 字段；没有再用 last_done / prev_close 推算。"""
    pct = normalize_change_pct(quote_obj)
    if pct is not None:
        return pct
    return compute_change_pct_fallback(quote_obj)


def get_last_price(quote_obj) -> str:
    """取展示用的最新价字符串；没有则显示 "-"。"""

    raw = get_attr_or_key(quote_obj, "last_done", "latest_price", "price")
    return "-" if raw is None else str(raw)


def is_us_trading_window_now() -> bool:
    """
    当前（按美东日历）是否处于「工作日盘前+盘中」窗口。

    实现细节：把「时:分」换算成从 0 点起的分钟数，便于和 4:00、16:00 比较。
    weekday()：周一=0 … 周日=6，>=5 表示周六日，美股常规休市，这里直接不算窗口。
    """
    now_et = datetime.now(US_EASTERN)
    if now_et.weekday() >= 5:
        return False

    hhmm = now_et.hour * 60 + now_et.minute
    premarket_start = 4 * 60  # 04:00 ET
    regular_end = 16 * 60  # 16:00 ET
    return premarket_start <= hhmm <= regular_end


def print_hits(hits: list[Hit], threshold: float) -> None:
    """把本轮回合筛中的标的打印出来；hits 已在 main 里按分类顺序排好序。"""
    now_et = datetime.now(US_EASTERN).strftime("%Y-%m-%d %H:%M:%S %Z")
    print(f"\n=== {now_et} | threshold <= {threshold:.2f}% ===")
    if not hits:
        print("No matching symbols.")
        return

    for item in hits:
        print(
            f"[{item.category}] {item.symbol:<10} "
            f"last={item.last_price:<12} "
            f"change={item.change_pct:>7.2f}%"
        )


def deal_screen_decliners() -> int:
    """
    程序入口。返回值给操作系统：0 正常结束，2 表示启动阶段配置/文件错误。

    主循环逻辑：
      不在交易窗口 → 只打印提示，不请求行情；
      在窗口内 → ctx.quote(代码列表) 一次拉齐 → 逐只算跌幅 → 收集 Hit → 排序 → 打印。
    """
    args = parse_args()
    # 从当前工作目录下的 .env 加载 LONGBRIDGE_* 等变量（若文件存在）。
    load_dotenv()

    missing = [
        key
        for key in ("LONGBRIDGE_APP_KEY", "LONGBRIDGE_APP_SECRET", "LONGBRIDGE_ACCESS_TOKEN")
        if not os.getenv(key)
    ]
    if missing:
        print(
            f"Missing env vars: {', '.join(missing)}\n"
            "Please export credentials first.",
            file=sys.stderr,
        )
        return 2

    try:
        symbols, symbol_to_category, category_order = load_watchlist(args.watchlist)
        # 每只票在去重列表里的下标，用于同一分类内按 watchlist 原始顺序排序。
        symbol_order = {s: i for i, s in enumerate(symbols)}
    except Exception as exc:
        print(f"Failed to load watchlist: {exc}", file=sys.stderr)
        return 2

    if not symbols:
        print("Watchlist is empty.", file=sys.stderr)
        return 2

    try:
        # QuoteContext：行情上下文；Config.from_apikey_env() 从环境变量读三件套密钥。
        ctx = QuoteContext(Config.from_apikey_env())
    except Exception as exc:
        print(f"Failed to initialize Longbridge quote context: {exc}", file=sys.stderr)
        return 2

    print(f"Loaded {len(symbols)} symbols from {args.watchlist}")
    print(f"Refresh every {args.interval}s. Press Ctrl+C to stop.")

    # 无限循环：每一轮叫一个「周期」。--once 时跑完一轮就 return。
    while True:
        try:
            if not is_us_trading_window_now():
                now_et = datetime.now(US_EASTERN).strftime("%Y-%m-%d %H:%M:%S %Z")
                print(f"\n=== {now_et} ===")
                print("Outside US premarket/regular hours. Skip this cycle.")
            else:
                # 一次请求带多个代码，比逐个请求更高效，也减少触发限频的概率。
                resp = ctx.quote(symbols)
                # 建「代码 → 行情对象」的字典，后面按 watchlist 顺序遍历时 O(1) 查找。
                quote_by_symbol = {}
                for q in resp:
                    symbol = get_attr_or_key(q, "symbol")
                    if symbol:
                        quote_by_symbol[str(symbol)] = q

                if args.debug and resp:
                    print("DEBUG raw first quote:", resp[0])

                hits: list[Hit] = []
                for symbol in symbols:
                    q = quote_by_symbol.get(symbol)
                    if q is None:
                        continue
                    change_pct = get_change_pct(q)

                    if args.debug_symbol and symbol == args.debug_symbol.strip().upper():
                        dbg_last = get_attr_or_key(q, "last_done", "latest_price", "price")
                        dbg_prev = get_attr_or_key(q, "prev_close", "previous_close")
                        dbg_field = normalize_change_pct(q)
                        dbg_fallback = compute_change_pct_fallback(q)
                        print(
                            f"DEBUG {symbol} | last_done={dbg_last} prev_close={dbg_prev} "
                            f"field_pct={dbg_field} fallback_pct={dbg_fallback} used_pct={change_pct}"
                        )

                    # threshold 默认 -3.0：change_pct 要「小于等于」-3 才算大跌（例如 -3.5 命中）。
                    if change_pct is None or change_pct > args.threshold:
                        continue

                    for category in symbol_to_category.get(symbol, []):
                        hits.append(
                            Hit(
                                category=category,
                                order=category_order[category],
                                symbol=symbol,
                                last_price=get_last_price(q),
                                change_pct=change_pct,
                                timestamp_et=datetime.now(US_EASTERN).strftime("%H:%M:%S"),
                            )
                        )

                # 先按分类在 JSON 中的顺序，再按该分类下列表中的代码顺序。
                hits.sort(key=lambda x: (x.order, symbol_order.get(x.symbol, 10**9)))
                print_hits(hits, args.threshold)
        except KeyboardInterrupt:
            # 用户在终端按 Ctrl+C 时会抛出此异常，友好退出而不是打印一长串报错栈。
            print("\nStopped by user.")
            return 0
        except Exception as exc:
            # 网络抖动、API 临时错误等：打印警告但不退出进程，下一轮继续试。
            print(f"\n[WARN] cycle failed: {exc}")
            print("Will continue next cycle.")

        if args.once:
            return 0
        time.sleep(args.interval)
