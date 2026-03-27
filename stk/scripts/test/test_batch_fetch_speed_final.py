#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量数据源性能测试脚本 (修复版)
使用腾讯数据源 + EastMoney 数据源,30 线程
"""

import time
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from loguru import logger
import finshare as fs
import akshare as ak
import pandas as pd


class DataSourceTest:
    """数据源性能测试"""

    def __init__(self):
        self.lock = threading.Lock()

        # 导入数据源 (仅使用 Tencent,因为 EastMoney 有连接问题)
        from finshare.sources import TencentDataSource
        self.tencent_source = TencentDataSource()

        logger.info(f"初始化数据源完成: Tencent")

    def convert_to_dataframe(self, data_list):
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
                'change_pct': None,
                'turnover_rate': None,
                'pe_ratio': None,
                'pb_ratio': None,
                'total_market_cap': None,
                'circ_market_cap': None,
            })

        df = pd.DataFrame(rows)
        if not df.empty:
            df['change_pct'] = df['close_price'].pct_change() * 100

        return df

    def fetch_stock(self, code: str, start_date: str, end_date: str) -> tuple:
        """使用 Tencent 数据源获取数据"""
        try:
            start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
            end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

            data_list = self.tencent_source.get_historical_data(
                code=code,
                start_date=start_dt,
                end_date=end_dt,
                adjustment=fs.models.AdjustmentType.NONE
            )

            df = self.convert_to_dataframe(data_list)
            if df is not None and not df.empty:
                return (code, df, None)
            else:
                return (code, None, "DataFrame 为空")
        except Exception as e:
            return (code, None, str(e))

    def get_stock_list(self, count: int = 1000) -> list:
        """获取股票列表"""
        logger.info(f"正在获取前 {count} 只股票...")
        try:
            stock_list = ak.stock_info_a_code_name()
            logger.success(f"获取到 {len(stock_list)} 只股票")

            # 只取前 count 只
            stock_list = stock_list.head(count)

            # 转换为 finshare 格式
            stock_codes = []
            for _, row in stock_list.iterrows():
                code = row['code']
                if code.startswith('6'):
                    stock_codes.append(f"{code}.SH")
                elif code.startswith('0') or code.startswith('3'):
                    stock_codes.append(f"{code}.SZ")

            logger.success(f"筛选出 {len(stock_codes)} 只股票")
            return stock_codes

        except Exception as e:
            logger.error(f"获取股票列表失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return []

    def test_performance(self, stock_codes: list, start_date: str, end_date: str,
                        max_workers: int = 30) -> dict:
        """测试性能"""
        logger.info("=" * 80)
        logger.info(f"测试配置: {max_workers} 线程 (Tencent)")
        logger.info(f"股票数量: {len(stock_codes)}")
        logger.info(f"日期范围: {start_date} ~ {end_date}")
        logger.info("=" * 80)

        start_time = time.time()
        results = []
        success_count = 0
        failed_count = 0
        completed = 0
        last_progress_time = start_time
        last_completed = 0

        def update_progress():
            nonlocal completed, success_count, failed_count, last_progress_time, last_completed
            current_time = time.time()
            elapsed_since_last = current_time - last_progress_time

            if elapsed_since_last >= 5:  # 每 5 秒输出一次进度
                completed_delta = completed - last_completed
                speed = completed_delta / elapsed_since_last if elapsed_since_last > 0 else 0
                elapsed_total = current_time - start_time
                avg_speed = completed / elapsed_total if elapsed_total > 0 else 0

                remaining = len(stock_codes) - completed
                eta_seconds = remaining / avg_speed if avg_speed > 0 else 0
                eta_minutes = eta_seconds / 60

                logger.info(
                    f"进度: {completed}/{len(stock_codes)} "
                    f"({completed/len(stock_codes)*100:.1f}%) | "
                    f"成功: {success_count} | 失败: {failed_count} | "
                    f"速度: {speed:.1f} 股/秒 (平均: {avg_speed:.1f}) | "
                    f"预计剩余: {eta_minutes:.1f} 分钟"
                )

                last_progress_time = current_time
                last_completed = completed

        def process_result(future):
            nonlocal completed, success_count, failed_count
            try:
                code, df, error = future.result()

                with self.lock:
                    results.append((code, df, error))

                    if df is not None and not df.empty:
                        success_count += 1
                    else:
                        failed_count += 1
            except Exception as e:
                with self.lock:
                    failed_count += 1
            finally:
                with self.lock:
                    completed += 1
                    if completed % 50 == 0:
                        update_progress()

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self.fetch_stock, code, start_date, end_date): code
                for code in stock_codes
            }

            for future in as_completed(futures):
                process_result(future)

        elapsed = time.time() - start_time

        # 输出失败详情 (限制输出数量)
        if failed_count > 0:
            logger.info("\n失败详情 (显示前10个):")
            failed_list = [(code, error) for code, df, error in results if df is None or df.empty]
            for code, error in failed_list[:10]:
                logger.info(f"  - {code}: {error[:80] if error else '未知错误'}")
            if len(failed_list) > 10:
                logger.info(f"  ... 还有 {len(failed_list) - 10} 个失败")

        logger.success("=" * 80)
        logger.success("测试完成!")
        logger.success(f"总耗时: {elapsed:.2f} 秒 ({elapsed/60:.2f} 分钟)")
        logger.success(f"平均速度: {len(stock_codes)/elapsed:.2f} 股/秒")
        logger.success(f"成功: {success_count}/{len(stock_codes)} ({success_count/len(stock_codes)*100:.1f}%)")
        logger.success(f"失败: {failed_count}/{len(stock_codes)} ({failed_count/len(stock_codes)*100:.1f}%)")
        logger.success("=" * 80)

        return {
            'elapsed': elapsed,
            'success_count': success_count,
            'failed_count': failed_count,
            'results': results
        }


def main():
    """主函数"""
    logger.info("=" * 80)
    logger.info("批量数据源性能测试 (Tencent)")
    logger.info("=" * 80)

    # 配置
    test_count = 100  # 测试股票数量
    max_workers = 30   # 线程数
    # 使用近期日期 (近 2 天)
    from datetime import timedelta
    end_date = datetime.now().strftime("%Y-%m-%d")
    start_date = (datetime.now() - timedelta(days=2)).strftime("%Y-%m-%d")

    tester = DataSourceTest()

    # 获取股票列表
    stock_codes = tester.get_stock_list(test_count)
    if not stock_codes:
        logger.error("未获取到股票列表,退出测试")
        return

    # 测试
    logger.info("\n\n")
    logger.info("#" * 80)
    logger.info(f"# 测试: {test_count} 只股票, {max_workers} 线程")
    logger.info("#" * 80)
    result = tester.test_performance(stock_codes, start_date, end_date, max_workers)

    # 计算理论时间
    logger.info("\n性能分析:")
    elapsed = result['elapsed']
    avg_time_per_stock = elapsed / test_count
    logger.info(f"  平均每只股票耗时: {avg_time_per_stock:.3f} 秒")
    logger.info(f"  理论并发数: {test_count / elapsed:.1f} 股/秒")
    logger.info(f"  线程利用率: {(test_count / elapsed) / max_workers * 100:.1f}%")

    logger.info("#" * 80)


if __name__ == "__main__":
    main()
