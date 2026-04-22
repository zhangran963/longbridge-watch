"""
命令行参数：与业务逻辑解耦，仅定义 argparse 入口。
"""

from __future__ import annotations

import argparse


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
        default=False,
        action="store_true",
        help="只跑主循环一轮后退出（由 main 在 run_cycle 之后结束进程）",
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
