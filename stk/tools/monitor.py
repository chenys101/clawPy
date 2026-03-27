#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""监控数据抓取进度"""

import sqlite3
import time
import subprocess


def monitor():
    """监控抓取进度"""
    print("="*80)
    print("数据抓取进度监控")
    print("="*80)

    # 检查进程是否还在运行
    result = subprocess.run(['pgrep', '-f', 'fetch_one_year_data.py'],
                          capture_output=True, text=True)

    if result.returncode != 0:
        print("\n✓ 抓取任务已完成")
    else:
        print("\n⏳ 抓取任务正在进行中...")

    # 查询数据库
    conn = sqlite3.connect("/workspace/stock_data.db")
    cursor = conn.cursor()

    # 总股票数
    cursor.execute("SELECT COUNT(DISTINCT code) FROM stock_info WHERE market IN ('SZ', 'SH')")
    total_stocks = cursor.fetchone()[0]

    # 已抓取股票数
    cursor.execute("SELECT COUNT(DISTINCT code) FROM daily_quotes")
    fetched_stocks = cursor.fetchone()[0]

    # 总记录数
    cursor.execute("SELECT COUNT(*) FROM daily_quotes")
    total_records = cursor.fetchone()[0]

    # 日期范围
    cursor.execute("SELECT MIN(trade_date), MAX(trade_date) FROM daily_quotes")
    date_range = cursor.fetchone()

    # 最新记录
    cursor.execute("""
        SELECT code, trade_date, close_price
        FROM daily_quotes
        ORDER BY trade_date DESC, code DESC
        LIMIT 5
    """)
    latest_records = cursor.fetchall()

    conn.close()

    # 显示进度
    print(f"\n📊 数据库统计:")
    print(f"  目标股票数: {total_stocks}")
    print(f"  已抓取股票: {fetched_stocks}")
    print(f"  总记录数: {total_records}")

    if total_stocks > 0:
        progress = fetched_stocks / total_stocks * 100
        print(f"  进度: {progress:.2f}% ({fetched_stocks}/{total_stocks})")

    print(f"\n📅 日期范围: {date_range[0]} 至 {date_range[1]}")

    if latest_records:
        print(f"\n📌 最新记录:")
        for code, trade_date, close_price in latest_records:
            print(f"  {code} {trade_date} 收盘: {close_price:.2f}")

    # 显示日志
    print(f"\n📝 最新日志:")
    result = subprocess.run(['tail', '-5', '/workspace/fetch.log'],
                          capture_output=True, text=True)
    if result.returncode == 0:
        print(result.stdout)

    print("="*80)


if __name__ == "__main__":
    monitor()
