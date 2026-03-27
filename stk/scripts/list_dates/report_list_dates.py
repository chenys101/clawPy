#!/usr/bin/env python3
import sqlite3
from datetime import datetime, timedelta

DB_PATH = '/workspace/stock_data.db'
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

print('='*80)
print('上市日期数据完整性报告')
print('='*80)

# 总体统计
cursor.execute('SELECT COUNT(*) FROM stock_info')
total = cursor.fetchone()[0]

cursor.execute("SELECT COUNT(*) FROM stock_info WHERE list_date IS NOT NULL AND list_date != '' AND list_date != 'nan'")
has_date = cursor.fetchone()[0]

print(f'\n总体:')
print(f'  总股票数: {total}')
print(f'  有上市日期: {has_date} ({has_date/total*100:.1f}%)')
print(f'  缺失: {total - has_date} ({(total-has_date)/total*100:.1f}%)')

# 各市场统计
print('\n各市场统计:')
for market, market_name in [('sh', '上海'), ('sz', '深圳'), ('bj', '北京')]:
    cursor.execute(f"SELECT COUNT(*) FROM stock_info WHERE market = '{market}'")
    m_total = cursor.fetchone()[0]

    cursor.execute(f"SELECT COUNT(*) FROM stock_info WHERE market = '{market}' AND list_date IS NOT NULL AND list_date != '' AND list_date != 'nan'")
    m_has = cursor.fetchone()[0]

    print(f'  {market_name}市场: {m_has}/{m_total} ({m_has/m_total*100 if m_total>0 else 0:.1f}%)')

# 上市时间分布
one_year_ago = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
cursor.execute("""SELECT COUNT(*) FROM stock_info WHERE list_date IS NOT NULL AND list_date != '' AND list_date != 'nan' AND list_date < ?""", (one_year_ago,))
old_stocks = cursor.fetchone()[0]

cursor.execute("""SELECT COUNT(*) FROM stock_info WHERE list_date IS NOT NULL AND list_date != '' AND list_date != 'nan' AND list_date >= ?""", (one_year_ago,))
new_stocks = cursor.fetchone()[0]

print(f'\n上市时间分布:')
print(f'  上市>1年: {old_stocks} ({old_stocks/has_date*100 if has_date>0 else 0:.1f}%)')
print(f'  上市<1年: {new_stocks} ({new_stocks/has_date*100 if has_date>0 else 0:.1f}%)')

# 缺失上市日期的股票
if total - has_date > 0:
    cursor.execute("""SELECT code, name FROM stock_info WHERE list_date IS NULL OR list_date = '' OR list_date = 'nan' ORDER BY code LIMIT 20""")
    missing = cursor.fetchall()
    print(f'\n缺失上市日期的股票(共{total-has_date}只):')
    for code, name in missing:
        print(f'  {code} | {name}')

conn.close()
print('\n' + '='*80)
