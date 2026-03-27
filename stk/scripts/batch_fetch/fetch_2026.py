
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""执行2026年数据拉取"""
import sys
sys.path.insert(0, '/workspace/py_workspace')

from datetime import datetime
import sqlite3
import os

# 检查数据库状态
db_path = '/workspace/stock_data.db'

print("=" * 60)
print(f"开始执行: {datetime.now()}")
print("=" * 60)

# 检查数据库中的年份表
if os.path.exists(db_path):
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    cursor.execute("""
        SELECT name FROM sqlite_master
        WHERE type='table' AND name LIKE 'daily_quotes_%'
        ORDER BY name DESC
    """)
    tables = cursor.fetchall()
    
    print("\n数据库中的年份行情表:")
    if tables:
        for t in tables:
            table_name = t[0]
            cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
            count = cursor.fetchone()[0]
            cursor.execute(f"SELECT MIN(trade_date), MAX(trade_date) FROM {table_name}")
            d_range = cursor.fetchone()
            print(f"  {table_name}: {count:,} 条记录, 日期 {d_range[0]} 至 {d_range[1]}")
    else:
        print("  (暂无数据)")
    
    conn.close()
else:
    print("数据库不存在，将自动创建")

# 执行拉取任务
print("\n" + "=" * 60)
print("开始拉取2026年数据...")
print("=" * 60)

from core.fetcher import StockDataFetcher

# 创建拉取器实例
fetcher = StockDataFetcher(db_path=db_path)

# 执行拉取任务（2026年全年）
try:
    fetcher.run_task()
    print("\n" + "=" * 60)
    print("2026年数据拉取完成！")
    print("=" * 60)
except Exception as e:
    print(f"\n拉取失败: {e}")
