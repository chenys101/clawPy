#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
查询RPS历史数据并生成趋势分析

使用方法：
    # 查看某只股票的RPS趋势
    python3 query_rps_history.py --code 000001.SZ

    # 查看多个周期
    python3 query_rps_history.py --code 000001.SZ --periods 60,120,250

    # 查看特定天数
    python3 query_rps_history.py --code 000001.SZ --days 60

    # 查看特定日期的RPS排名
    python3 query_rps_history.py --date 2026-03-13 --period 120 --top 20
"""

import argparse
import sqlite3
import pandas as pd
import sys
from pathlib import Path
from loguru import logger

# 添加父目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from core.rps import RPSCalculator
from core.config import DB_PATH


def query_stock_rps_trend(code: str, periods: list, days: int = 30):
    """查询股票RPS趋势"""
    logger.info(f"\n查询股票 {code} 的RPS趋势")

    calculator = RPSCalculator(db_path=DB_PATH)

    for period in periods:
        print(f"\n{'='*80}")
        print(f"{code} - {period}日 RPS 趋势 (最近{days}个交易日)")
        print(f"{'='*80}")

        df = calculator.get_historical_rps(code, period, days)

        if df.empty:
            print(f"没有找到 {period}日 RPS 数据")
            continue

        # 按日期升序排列
        df = df.sort_values('end_date')

        # 格式化输出
        df_display = df[['end_date', 'rps', 'change_pct', 'rank']].copy()
        df_display.columns = ['日期', 'RPS', '涨跌幅(%)', '排名']
        df_display['涨跌幅(%)'] = df_display['涨跌幅(%)'].round(2)
        df_display['RPS'] = df_display['RPS'].round(2)

        print(df_display.to_string(index=False))

        # 显示统计信息
        latest_rps = df.iloc[-1]['rps']
        max_rps = df['rps'].max()
        min_rps = df['rps'].min()
        avg_rps = df['rps'].mean()

        print(f"\n统计信息:")
        print(f"  最新RPS: {latest_rps:.2f}")
        print(f"  最高RPS: {max_rps:.2f}")
        print(f"  最低RPS: {min_rps:.2f}")
        print(f"  平均RPS: {avg_rps:.2f}")


def query_date_rps_ranking(date: str, period: int, top_n: int = 50, min_rps: float = 80.0):
    """查询某日的RPS排名"""
    print(f"\n{'='*80}")
    print(f"{date} - {period}日 RPS 排名前{top_n} (RPS>={min_rps})")
    print(f"{'='*80}")

    conn = sqlite3.connect(DB_PATH)

    try:
        # 查询RPS排名
        query = """
            SELECT rv.code, si.name, rv.rps, rv.change_pct, rv.rank
            FROM rps_values rv
            LEFT JOIN stock_info si ON rv.code = si.code
            WHERE rv.period = ? AND rv.end_date = ? AND rv.rps >= ?
            ORDER BY rv.rps DESC, rv.code ASC
            LIMIT ?
        """
        df = pd.read_sql_query(query, conn, params=(period, date, min_rps, top_n))

        if df.empty:
            print(f"没有找到符合条件的股票 (RPS>={min_rps})")
            return

        # 格式化输出
        df_display = df[['rank', 'code', 'name', 'rps', 'change_pct']].copy()
        df_display.columns = ['排名', '代码', '名称', 'RPS', '涨跌幅(%)']
        df_display['涨跌幅(%)'] = df_display['涨跌幅(%)'].round(2)
        df_display['RPS'] = df_display['RPS'].round(2)

        print(df_display.to_string(index=False))
        print(f"\n共找到 {len(df)} 只股票")

        # 统计信息
        avg_rps = df['rps'].mean()
        print(f"平均RPS: {avg_rps:.2f}")

    finally:
        conn.close()


def list_available_dates(period: int = None, limit: int = 20):
    """列出可用的交易日期"""
    print(f"\n{'='*80}")
    print("可用交易日期")
    print(f"{'='*80}")

    conn = sqlite3.connect(DB_PATH)

    try:
        if period:
            query = """
                SELECT DISTINCT end_date, COUNT(*) as stock_count
                FROM rps_values
                WHERE period = ?
                GROUP BY end_date
                ORDER BY end_date DESC
                LIMIT ?
            """
            df = pd.read_sql_query(query, conn, params=(period, limit))
            df.columns = ['日期', '股票数量']
        else:
            query = """
                SELECT DISTINCT end_date, COUNT(*) as stock_count
                FROM rps_values
                GROUP BY end_date
                ORDER BY end_date DESC
                LIMIT ?
            """
            df = pd.read_sql_query(query, conn, params=(limit,))
            df.columns = ['日期', '股票数量']

        print(df.to_string(index=False))

    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description='查询RPS历史数据')
    parser.add_argument('--code', type=str, help='股票代码 (如: 000001.SZ)')
    parser.add_argument('--periods', type=str, default='60,120,250', help='RPS周期，逗号分隔 (如: 60,120,250)')
    parser.add_argument('--days', type=int, default=30, help='查询天数')
    parser.add_argument('--date', type=str, help='查询特定日期的RPS排名')
    parser.add_argument('--period', type=int, default=120, help='RPS周期')
    parser.add_argument('--top', type=int, default=50, help='返回前N只股票')
    parser.add_argument('--min-rps', type=float, default=80.0, help='最低RPS值')
    parser.add_argument('--list-dates', action='store_true', help='列出可用日期')

    args = parser.parse_args()

    try:
        if args.list_dates:
            list_available_dates(args.period)
        elif args.code:
            # 查询股票RPS趋势
            periods = [int(p.strip()) for p in args.periods.split(',')]
            query_stock_rps_trend(args.code, periods, args.days)
        elif args.date:
            # 查询某日RPS排名
            query_date_rps_ranking(args.date, args.period, args.top, args.min_rps)
        else:
            parser.print_help()

    except Exception as e:
        logger.error(f"查询失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)


if __name__ == "__main__":
    main()
