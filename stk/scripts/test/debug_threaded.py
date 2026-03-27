#!/usr/bin/env python3
"""调试多线程数据获取"""

import time
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from finshare.sources import TencentDataSource, EastMoneyDataSource
import finshare as fs

# 初始化数据源
tencent_source = TencentDataSource()
eastmoney_source = EastMoneyDataSource()

# 测试代码
stock_codes = ["000001.SZ", "000002.SZ", "600000.SH"]
start_date = (datetime.now() - timedelta(days=30)).date()
end_date = datetime.now().date()

print(f"测试股票: {stock_codes}")
print(f"日期范围: {start_date} ~ {end_date}")
print("=" * 60)

def fetch_with_tencent(code):
    try:
        data_list = tencent_source.get_historical_data(
            code=code,
            start_date=start_date,
            end_date=end_date,
            adjustment=fs.models.AdjustmentType.NONE
        )
        print(f"[Tencent] {code}: 返回类型 {type(data_list)}, 长度 {len(data_list) if data_list else 0}")
        return (code, data_list, None)
    except Exception as e:
        print(f"[Tencent] {code}: 错误 {e}")
        return (code, None, str(e))

def fetch_with_eastmoney(code):
    try:
        data_list = eastmoney_source.get_historical_data(
            code=code,
            start_date=start_date,
            end_date=end_date,
            adjustment=fs.models.AdjustmentType.NONE
        )
        print(f"[EastMoney] {code}: 返回类型 {type(data_list)}, 长度 {len(data_list) if data_list else 0}")
        return (code, data_list, None)
    except Exception as e:
        print(f"[EastMoney] {code}: 错误 {e}")
        return (code, None, str(e))

# 测试多线程
print("\n多线程测试:")
with ThreadPoolExecutor(max_workers=2) as executor:
    futures = []
    for code in stock_codes:
        futures.append(executor.submit(fetch_with_tencent, code))
        futures.append(executor.submit(fetch_with_eastmoney, code))

    results = []
    for future in futures:
        code, data, error = future.result()
        results.append((code, data, error))

print(f"\n总共完成 {len(results)} 个任务")
print(f"成功: {sum(1 for _, data, _ in results if data is not None)}")
