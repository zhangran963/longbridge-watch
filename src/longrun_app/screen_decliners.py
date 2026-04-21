#!/usr/bin/env python3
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


US_EASTERN = ZoneInfo("America/New_York")


@dataclass
class Hit:
    category: str
    order: int
    symbol: str
    last_price: str
    change_pct: float
    timestamp_et: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Screen US symbols that drop below threshold in premarket/regular hours."
    )
    parser.add_argument(
        "--watchlist",
        default="watchlist.json",
        help="Path to watchlist json file (default: watchlist.json)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=-3.0,
        help="Decline threshold in percent (default: -3.0)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=10,
        help="Refresh interval seconds (default: 10)",
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run only one scan cycle and exit",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Print one raw quote object each cycle for field verification",
    )
    parser.add_argument(
        "--debug-symbol",
        default="",
        help="Print detailed computed fields for one symbol, e.g. NEM.US",
    )
    return parser.parse_args()


def load_watchlist(path: str) -> tuple[list[str], dict[str, list[str]], dict[str, int]]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, dict) or not data:
        raise ValueError("watchlist must be a non-empty JSON object of category -> symbol list")

    flat_symbols: list[str] = []
    category_order: dict[str, int] = {}
    symbol_to_category: dict[str, list[str]] = {}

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
            symbol_to_category.setdefault(symbol, []).append(category)

    deduped_symbols = list(dict.fromkeys(flat_symbols))
    return deduped_symbols, symbol_to_category, category_order


def get_attr_or_key(obj, *names):
    for name in names:
        if hasattr(obj, name):
            value = getattr(obj, name)
            if value is not None:
                return value
        if isinstance(obj, dict) and name in obj and obj[name] is not None:
            return obj[name]
    return None


def to_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except Exception:
        return None


def normalize_change_pct(quote_obj) -> float | None:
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
    # Some APIs return ratio like -0.031; convert it to percent.
    if -1.0 <= val <= 1.0:
        return val * 100.0
    return val


def compute_change_pct_fallback(quote_obj) -> float | None:
    last_done = to_float(get_attr_or_key(quote_obj, "last_done", "latest_price", "price"))
    prev_close = to_float(get_attr_or_key(quote_obj, "prev_close", "previous_close"))
    if last_done is None or prev_close is None or prev_close == 0:
        return None
    return (last_done - prev_close) / prev_close * 100.0


def get_change_pct(quote_obj) -> float | None:
    pct = normalize_change_pct(quote_obj)
    if pct is not None:
        return pct
    return compute_change_pct_fallback(quote_obj)


def get_last_price(quote_obj) -> str:
    raw = get_attr_or_key(quote_obj, "last_done", "latest_price", "price")
    return "-" if raw is None else str(raw)


def is_us_trading_window_now() -> bool:
    now_et = datetime.now(US_EASTERN)
    if now_et.weekday() >= 5:
        return False

    hhmm = now_et.hour * 60 + now_et.minute
    premarket_start = 4 * 60
    regular_end = 16 * 60
    return premarket_start <= hhmm <= regular_end


def print_hits(hits: list[Hit], threshold: float) -> None:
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


def main() -> int:
    args = parse_args()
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
        symbol_order = {s: i for i, s in enumerate(symbols)}
    except Exception as exc:
        print(f"Failed to load watchlist: {exc}", file=sys.stderr)
        return 2

    if not symbols:
        print("Watchlist is empty.", file=sys.stderr)
        return 2

    try:
        ctx = QuoteContext(Config.from_apikey_env())
    except Exception as exc:
        print(f"Failed to initialize Longbridge quote context: {exc}", file=sys.stderr)
        return 2

    print(f"Loaded {len(symbols)} symbols from {args.watchlist}")
    print(f"Refresh every {args.interval}s. Press Ctrl+C to stop.")

    while True:
        try:
            if not is_us_trading_window_now():
                now_et = datetime.now(US_EASTERN).strftime("%Y-%m-%d %H:%M:%S %Z")
                print(f"\n=== {now_et} ===")
                print("Outside US premarket/regular hours. Skip this cycle.")
            else:
                resp = ctx.quote(symbols)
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

                hits.sort(key=lambda x: (x.order, symbol_order.get(x.symbol, 10**9)))
                print_hits(hits, args.threshold)
        except KeyboardInterrupt:
            print("\nStopped by user.")
            return 0
        except Exception as exc:
            print(f"\n[WARN] cycle failed: {exc}")
            print("Will continue next cycle.")

        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
