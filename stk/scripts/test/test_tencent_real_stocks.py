#!/usr/bin/env python3
"""使用真实股票列表测试 Tencent 数据源"""

import time
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from finshare.sources import TencentDataSource
import finshare as fs
import pandas as pd
import akshare as ak

# 初始化数据源
tencent_source = TencentDataSource()

# 测试配置
test_count = 100
end_date = datetime.now().strftime("%Y-%m-%d")
start_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")

# 获取真实股票列表
print("获取股票列表...")
stock_list = ak.stock_info_a_code_name().head(test_count)

# 转换为 finshare 格式
stock_codes = []
for _, row in stock_list.iterrows():
    code = row['code']
    if code.startswith('6'):
        stock_codes.append(f"{code}.SH")
    elif code.startswith('0') or code.startswith('3'):
        stock_codes.append(f"{code}.SZ")

print(f"测试配置:")
print(f"  股票数量: {len(stock_codes)}")
print(f"  日期范围: {start_date} ~ {end_date}")
print("=" * 60)

def convert_to_dataframe(data_list):
    """将 finshare 的历史数据列表转换为 DataFrame"""
    if not data_list:
        return None

    rows = []
    for item in data_list:
        rows.append({
            'trade_date': item.trade_date.strftime('%Y-%m-%d') if item.trade_date else '',
            'open_price': float(item.open_price),
            'high_price': float(item.high_price),
            'low_price': float(item.low_price),
            'close_price': float(item.close_price),
            'volume': int(item.volume),
            'amount': float(item.amount) if item.amount else 0,
        })

    df = pd.DataFrame(rows)
    return df

def fetch_stock(code):
    """获取单只股票数据"""
    try:
        start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
        end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

        data_list = tencent_source.get_historical_data(
            code=code,
            start_date=start_dt,
            end_date=end_dt,
            adjustment=fs.models.AdjustmentType.NONE
        )

        df = convert_to_dataframe(data_list)
        if df is not None and not df.empty:
            return (code, df, None)
        else:
            return (code, None, "DataFrame 为空")
    except Exception as e:
        return (code, None, str(e))

# 多线程测试
start_time = time.time()
results = []

with ThreadPoolExecutor(max_workers=15) as executor:
    futures = [executor.submit(fetch_stock, code) for code in stock_codes]

    for i, future in enumerate(futures):
        code, df, error = future.result()
        results.append((code, df, error))

        if (i + 1) % 10 == 0:
            elapsed = time.time() - start_time
            speed = (i + 1) / elapsed
            print(f"进度: {i + 1}/{len(stock_codes)} | 速度: {speed:.2f} 股/秒")

elapsed = time.time() - start_time

# 统计结果
success_count = sum(1 for _, df, _ in results if df is not None and not df.empty)
failed_count = len(results) - success_count

print("\n" + "=" * 60)
print("测试结果:")
print(f"  总耗时: {elapsed:.2f} 秒 ({elapsed/60:.2f} 分钟)")
print(f"  平均速度: {len(stock_codes)/elapsed:.2f} 股/秒")
print(f"  成功: {success_count}/{len(stock_codes)} ({success_count/len(stock_codes)*100:.1f}%)")
print(f"  失败: {failed_count}/{len(stock_codes)} ({failed_count/len(stock_codes)*100:.1f}%)")

# 失败详情
if failed_count > 0:
    print("\n失败详情:")
    failed_list = [(code, error) for code, df, error in results if df is None or df.empty]
    for code, error in failed_list:
        print(f"  - {code}: {error}")
