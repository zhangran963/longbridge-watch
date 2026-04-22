"""
业务骨架：每一轮「该做什么」写在这里；main 只负责循环与异常隔离。

约定：
- 把「一轮要做的事」放在 run_cycle()（复杂时可拆私有方法或子模块）。
- 需要推送时用 notify.broadcast(NotificationPayload(...))，不要直接请求 Bark/Telegram URL。
- 若替换 ExampleWorker，请保留 build_worker(settings, notify, args) 作为装配入口，并在 main 中对接（或同步改 main）。
"""
from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from longbridge.openapi import Config, QuoteContext

import logging

from longrun_app.notifiers import NotificationPayload, NotificationService
from longrun_app.settings import Settings

logger = logging.getLogger(__name__)


def log_quote_event(event: str, **fields: object) -> None:
    """统一结构化事件日志入口；配合 LOG_JSON=true 可被 jq/rg 精确检索。"""
    logger.info("quote_event", extra={"event": event, **fields})


@dataclass
class ExampleWorkerState:
    """跨轮次状态：进程内内存；需要持久化请改数据库/文件并在 run_cycle 里读写。"""

    tick_index: int = 0
    last_duration_ms: float = 0.0


@dataclass
class ExampleWorker:

    settings: Settings
    args: argparse.Namespace
    notify: NotificationService
    ctx: QuoteContext
    symbols: list[str]
    symbol_to_category: dict[str, list[str]]
    category_order: dict[str, int]
    symbol_order: dict[str, int]
    run_once: bool = False
    state: ExampleWorkerState = field(default_factory=ExampleWorkerState)

    def run_cycle(self) -> None:
        """
        主循环每轮调用一次；执行时间应尽量可控，避免阻塞信号处理过久。
        与 settings.poll_interval_seconds 配合：本轮结束后再进入间隔 sleep。
        """
        t0 = time.perf_counter()
        self.state.tick_index += 1
        n = self.state.tick_index

        # logger.info("业务逻辑执行次数 n=%s", n)
        deal_screen_decliners(
            args=self.args,
            notify=self.notify,
            ctx=self.ctx,
            symbols=self.symbols,
            symbol_to_category=self.symbol_to_category,
            category_order=self.category_order,
            symbol_order=self.symbol_order,
        )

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


# (设置对象, 通知服务, CLI 参数) -> 工作对象
def build_worker(
    settings: Settings,
    args: argparse.Namespace,
    notify: NotificationService,
) -> ExampleWorker:
    """
    装配 Worker：main 只依赖此函数，便于单测 mock 或换成别的实现类。
    CLI 由 main 调用 parse_args() 后传入，避免本函数再读 sys.argv。
    """
    try:
        key, secret, token = settings.longbridge_api_credentials()
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc

    try:
        symbols, symbol_to_category, category_order = load_watchlist(args.watchlist)
        # symbols: 股票代码[str], 去重
        # symbol_to_category: { 股票代码: 类型[] }
        # category_order: 类型[], 类型的顺序
    except Exception as exc:
        raise RuntimeError(f"failed to load watchlist: {exc}") from exc

    if not symbols:
        raise RuntimeError("监听列表为空")

    try:
        # 创建行情上下文
        ctx = QuoteContext(Config.from_apikey(key, secret, token))
    except Exception as exc:
        raise RuntimeError(f"初始化长桥行情上下文失败: {exc}") from exc

    symbol_order = {s: i for i, s in enumerate(symbols)}

    logger.info("symbols: %s", symbols)
    logger.info("symbol_order: %s", symbol_order)
    # logger.info(
    #     "加载股票列表: 数量=%s 来源=%s 循环秒数=%s",
    #     len(symbols),
    #     args.watchlist,
    #     settings.poll_interval_seconds,
    # )

    return ExampleWorker(
        settings=settings,
        args=args,
        notify=notify,
        ctx=ctx,
        symbols=symbols,
        symbol_to_category=symbol_to_category,
        category_order=category_order,
        symbol_order=symbol_order,
        run_once=bool(args.once),
    )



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
        raise ValueError(f"watchlist 是由 { 'category': symbol[] } 组成的json对象")

    # 股票代码[str]
    flat_symbols: list[str] = []
    # 类型[], 类型的顺序
    category_order: dict[str, int] = {}
    # { 股票代码: 类型[] }
    symbol_to_category: dict[str, list[str]] = {}

    # enumerate 同时得到下标 idx 和 (分类名, 该分类下的列表)。
    # idx: 索引数字; category: 分类名; symbols: 该分类下的列表;
    for idx, (category, symbols) in enumerate(data.items()):
        if not isinstance(symbols, list):
            raise ValueError(f"类型 '{category}' 一定是list类型, 实际是{type(symbols)}")
        
        category_order[category] = idx
        for raw in symbols:
            if not isinstance(raw, str):
                raise ValueError(f"'{category}'下的股票代码一定得是string类型, 现在是: {raw!r}")
            symbol = raw.strip().upper()
            if not symbol.endswith(".US"):
                raise ValueError(f"只能以.US结尾的股票代码: {symbol}")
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


def deal_screen_decliners(
    args: argparse.Namespace,
    notify: NotificationService,
    ctx: QuoteContext,
    symbols: list[str],
    symbol_to_category: dict[str, list[str]],
    category_order: dict[str, int],
    symbol_order: dict[str, int],
) -> None:
    """
    单轮筛选逻辑：
      不在交易窗口 → 只打印提示，不请求行情；
      在窗口内 → ctx.quote(代码列表) 一次拉齐 → 逐只算跌幅 → 收集 Hit → 排序 → 打印。
    """

    if not is_us_trading_window_now():
        now_et = datetime.now(US_EASTERN).strftime("%Y-%m-%d %H:%M:%S %Z")
        print(f"\n=== {now_et} ===")
        logger.info("不在交易窗口")
        return

    # 一次请求带多个股票代码。
    resp = ctx.quote(symbols)
    # 建「代码 → 行情对象」的字典，后面按 watchlist 顺序遍历时 O(1) 查找。
    quote_by_symbol = {}
    for q in resp:
        symbol = get_attr_or_key(q, "symbol")
        if symbol:
            quote_by_symbol[str(symbol)] = q

    # 注: 空列表 [] -> False
    # if args.debug and resp:
    #     q0 = resp[0]
    #     symbol0 = str(get_attr_or_key(q0, "symbol") or "")
    #     log_quote_event(
    #         "quote_raw_sample",
    #         symbol=symbol0,
    #         last_done=to_float(get_attr_or_key(q0, "last_done", "latest_price", "price")),
    #         prev_close=to_float(get_attr_or_key(q0, "prev_close", "previous_close")),
    #         api_change_pct=normalize_change_pct(q0),
    #         fallback_change_pct=compute_change_pct_fallback(q0),
    #         trade_status=str(get_attr_or_key(q0, "trade_status") or ""),
    #     )

    # 收集符合条件的股票
    hits: list[Hit] = []
    for symbol in symbols:
        q = quote_by_symbol.get(symbol)
        if q is None:
            logger.warning("股票 %s 不存在", symbol)
            continue
        # 计算跌幅
        change_pct = get_change_pct(q)

        # [仅调试]有配置调试股票&匹配上时
        if args.debug_symbol and symbol == args.debug_symbol.strip().upper():
            dbg_last = get_attr_or_key(q, "last_done", "latest_price", "price")
            dbg_prev = get_attr_or_key(q, "prev_close", "previous_close")
            dbg_field = normalize_change_pct(q)
            dbg_fallback = compute_change_pct_fallback(q)
            log_quote_event(
                "quote_symbol_debug",
                symbol=symbol,
                last_done=to_float(dbg_last),
                prev_close=to_float(dbg_prev),
                api_change_pct=dbg_field,
                fallback_change_pct=dbg_fallback,
                used_change_pct=change_pct,
                threshold=args.threshold,
            )

        # 若 计算值>threshold, 跳过; 。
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
    log_quote_event(
        "cycle_summary",
        symbols_total=len(symbols),
        hits_count=len(hits),
        threshold=args.threshold,
    )
    print_hits(hits, args.threshold)

    # 触发通知
    if hits:
        top_n = 10
        lines = [
            f"[{item.category}] {item.symbol} {item.change_pct:.2f}%"
            for item in hits[:top_n]
        ]
        if len(hits) > top_n:
            lines.append(f"... (+{len(hits) - top_n} more)")
        body = "\n".join(lines)
        # 预留：后续可在这里添加防刷屏（去重/冷却窗口）策略。
        notify.broadcast(
            NotificationPayload(
                title=f"下跌提醒 ({len(hits)})",
                body=body,
            )
        )
