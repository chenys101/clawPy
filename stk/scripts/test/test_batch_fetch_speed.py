#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量数据源性能测试脚本
测试 1000 只股票,使用混合数据源 (15 线程 Tencent + 15 线程 EastMoney)
"""

import time
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from loguru import logger
import finshare as fs
import akshare as ak


class DataSourceTest:
    """数据源性能测试"""

    def __init__(self):
        self.lock = threading.Lock()
        self.tencent_source = None
        self.eastmoney_source = None

        # 导入数据源 (Sina 不支持历史数据,改用 EastMoney)
        from finshare.sources import TencentDataSource, EastMoneyDataSource
        self.tencent_source = TencentDataSource()
        self.eastmoney_source = EastMoneyDataSource()

        logger.info(f"初始化数据源完成: Tencent + EastMoney")

    def fetch_with_tencent(self, code: str, start_date: str, end_date: str) -> tuple:
        """使用 Tencent 数据源获取数据 (带重试和备用数据源)"""
        # 尝试多种代码格式
        code_formats = [code]  # 原始格式
        if '.SH' in code:
            code_formats.append(code.replace('.SH', ''))
        elif '.SZ' in code:
            code_formats.append(code.replace('.SZ', ''))
        elif '.BJ' in code:
            code_formats.append(code.replace('.BJ', ''))

        last_error = None

        # 首先尝试 Tencent
        for fmt_code in code_formats:
            for retry in range(2):  # 每种格式重试2次
                try:
                    start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

                    data_list = self.tencent_source.get_historical_data(
                        code=fmt_code,
                        start_date=start_dt,
                        end_date=end_dt,
                        adjustment=fs.models.AdjustmentType.NONE
                    )

                    df = self._convert_to_dataframe(data_list)
                    if df is not None and not df.empty:
                        logger.debug(f"[Tencent] {code} 格式 {fmt_code} 成功获取 {len(df)} 条")
                        return (code, 'tencent', df, None)
                except Exception as e:
                    last_error = str(e)
                    logger.debug(f"[Tencent] {code} 格式 {fmt_code} 重试 {retry+1}/2 失败: {e}")
                    import time
                    time.sleep(0.5)  # 重试前等待
                    continue

        # Tencent 失败,降级到默认数据源
        logger.debug(f"[Tencent->Fallback] {code} Tencent 失败,尝试默认数据源")
        try:
            df = fs.get_historical_data(code, start=start_date, end=end_date)
            if df is not None and not df.empty:
                logger.debug(f"[Fallback] {code} 默认数据源成功获取 {len(df)} 条")
                return (code, 'tencent-fallback', df, None)
        except Exception as e:
            logger.debug(f"[Fallback] {code} 默认数据源也失败: {e}")

        return (code, 'tencent', None, last_error or "所有格式和备用源均失败")

    def fetch_with_eastmoney(self, code: str, start_date: str, end_date: str) -> tuple:
        """使用 EastMoney 数据源获取数据 (带重试和备用数据源)"""
        # 尝试多种代码格式
        code_formats = [code]  # 原始格式
        if '.SH' in code:
            code_formats.append(code.replace('.SH', ''))
        elif '.SZ' in code:
            code_formats.append(code.replace('.SZ', ''))
        elif '.BJ' in code:
            code_formats.append(code.replace('.BJ', ''))

        last_error = None

        # 首先尝试 EastMoney
        for fmt_code in code_formats:
            for retry in range(2):  # 每种格式重试2次
                try:
                    start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                    end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

                    data_list = self.eastmoney_source.get_historical_data(
                        code=fmt_code,
                        start_date=start_dt,
                        end_date=end_dt,
                        adjustment=fs.models.AdjustmentType.NONE
                    )

                    df = self._convert_to_dataframe(data_list)
                    if df is not None and not df.empty:
                        logger.debug(f"[EastMoney] {code} 格式 {fmt_code} 成功获取 {len(df)} 条")
                        return (code, 'eastmoney', df, None)
                except Exception as e:
                    last_error = str(e)
                    logger.debug(f"[EastMoney] {code} 格式 {fmt_code} 重试 {retry+1}/2 失败: {e}")
                    import time
                    time.sleep(0.5)  # 重试前等待
                    continue

        # EastMoney 失败,降级到默认数据源
        logger.debug(f"[EastMoney->Fallback] {code} EastMoney 失败,尝试默认数据源")
        try:
            df = fs.get_historical_data(code, start=start_date, end=end_date)
            if df is not None and not df.empty:
                logger.debug(f"[Fallback] {code} 默认数据源成功获取 {len(df)} 条")
                return (code, 'eastmoney-fallback', df, None)
        except Exception as e:
            logger.debug(f"[Fallback] {code} 默认数据源也失败: {e}")

        return (code, 'eastmoney', None, last_error or "所有格式和备用源均失败")

    def fetch_with_default(self, code: str, start_date: str, end_date: str) -> tuple:
        """使用默认数据源 (finshare 自动选择)"""
        try:
            df = fs.get_historical_data(code, start=start_date, end=end_date)
            return (code, 'default', df, None)
        except Exception as e:
            return (code, 'default', None, str(e))

    def _convert_to_dataframe(self, data_list):
        """将 finshare 的历史数据列表转换为 DataFrame"""
        if not data_list:
            return None

        import pandas as pd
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

    def test_mixed_sources(self, stock_codes: list, start_date: str, end_date: str,
                         max_workers: int = 30) -> dict:
        """
        测试混合数据源性能
        一半线程使用 Tencent, 一半使用 EastMoney
        """
        logger.info("=" * 80)
        logger.info(f"测试配置: {max_workers} 线程 (Tencent: {max_workers//2}, EastMoney: {max_workers//2})")
        logger.info(f"股票数量: {len(stock_codes)}")
        logger.info(f"日期范围: {start_date} ~ {end_date}")
        logger.info("=" * 80)

        start_time = time.time()
        results = {'tencent': [], 'eastmoney': []}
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

                tencent_success = len([r for r in results['tencent'] if r[2] is not None])
                eastmoney_success = len([r for r in results['eastmoney'] if r[2] is not None])

                logger.info(
                    f"进度: {completed}/{len(stock_codes)} "
                    f"({completed/len(stock_codes)*100:.1f}%) | "
                    f"成功: {success_count} (Tencent:{tencent_success} EastMoney:{eastmoney_success}) | "
                    f"失败: {failed_count} | "
                    f"速度: {speed:.1f} 股/秒 (平均: {avg_speed:.1f}) | "
                    f"预计剩余: {eta_minutes:.1f} 分钟"
                )

                last_progress_time = current_time
                last_completed = completed

        def process_result(future):
            nonlocal completed, success_count, failed_count
            try:
                code, source, df, error = future.result()

                with self.lock:
                    results[source].append((code, df, error))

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

        # 创建两个线程池
        tencent_workers = max_workers // 2
        eastmoney_workers = max_workers - tencent_workers

        logger.info(f"线程池配置: Tencent={tencent_workers}, EastMoney={eastmoney_workers}")

        with ThreadPoolExecutor(max_workers=tencent_workers) as tencent_executor, \
             ThreadPoolExecutor(max_workers=eastmoney_workers) as eastmoney_executor:

            # 分配股票到不同的数据源
            half = len(stock_codes) // 2
            tencent_codes = stock_codes[:half]
            eastmoney_codes = stock_codes[half:]

            logger.info(f"股票分配: Tencent={len(tencent_codes)}, EastMoney={len(eastmoney_codes)}")

            # 提交任务到腾讯线程池
            tencent_futures = {
                tencent_executor.submit(self.fetch_with_tencent, code, start_date, end_date): code
                for code in tencent_codes
            }

            # 提交任务到东方财富线程池
            eastmoney_futures = {
                eastmoney_executor.submit(self.fetch_with_eastmoney, code, start_date, end_date): code
                for code in eastmoney_codes
            }

            # 收集结果
            all_futures = list(tencent_futures.keys()) + list(eastmoney_futures.keys())

            for future in as_completed(all_futures):
                process_result(future)

        elapsed = time.time() - start_time

        # 统计结果
        tencent_results = results['tencent']
        eastmoney_results = results['eastmoney']

        # 检查 df 是否为有效的 DataFrame
        import pandas as pd
        tencent_success = len([r for r in tencent_results if r[2] is not None and isinstance(r[2], pd.DataFrame) and not r[2].empty])
        tencent_failed = len(tencent_results) - tencent_success
        eastmoney_success = len([r for r in eastmoney_results if r[2] is not None and isinstance(r[2], pd.DataFrame) and not r[2].empty])
        eastmoney_failed = len(eastmoney_results) - eastmoney_success

        # 输出失败详情 (限制输出数量)
        logger.info("\n失败详情:")
        logger.info(f"  Tencent 失败的股票 (显示前10个):")
        tencent_failed_list = [(code, df, error) for code, df, error in tencent_results
                             if df is None or not isinstance(df, pd.DataFrame) or df.empty]
        for code, df, error in tencent_failed_list[:10]:
            logger.info(f"    - {code}: {error[:50] if error else '未知错误'}")
        if len(tencent_failed_list) > 10:
            logger.info(f"    ... 还有 {len(tencent_failed_list) - 10} 个失败")

        logger.info(f"  EastMoney 失败的股票 (显示前10个):")
        eastmoney_failed_list = [(code, df, error) for code, df, error in eastmoney_results
                           if df is None or not isinstance(df, pd.DataFrame) or df.empty]
        for code, df, error in eastmoney_failed_list[:10]:
            logger.info(f"    - {code}: {error[:50] if error else '未知错误'}")
        if len(eastmoney_failed_list) > 10:
            logger.info(f"    ... 还有 {len(eastmoney_failed_list) - 10} 个失败")

        logger.success("=" * 80)
        logger.success("测试完成!")
        logger.success(f"总耗时: {elapsed:.2f} 秒 ({elapsed/60:.2f} 分钟)")
        logger.success(f"平均速度: {len(stock_codes)/elapsed:.2f} 股/秒")
        logger.success("")
        logger.success("数据源统计:")
        logger.success(f"  Tencent:   成功 {tencent_success}/{len(tencent_results)} ({tencent_success/len(tencent_results)*100:.1f}%) 失败{tencent_failed}")
        logger.success(f"  EastMoney: 成功 {eastmoney_success}/{len(eastmoney_results)} ({eastmoney_success/len(eastmoney_results)*100:.1f}%) 失败{eastmoney_failed}")
        logger.success(f"  总计:      成功 {success_count}/{len(stock_codes)} ({success_count/len(stock_codes)*100:.1f}%)")
        logger.success("=" * 80)

        return {
            'elapsed': elapsed,
            'success_count': success_count,
            'failed_count': failed_count,
            'tencent_success': tencent_success,
            'eastmoney_success': eastmoney_success,
            'results': results
        }

    def test_default_source(self, stock_codes: list, start_date: str, end_date: str,
                          max_workers: int = 30) -> dict:
        """测试默认数据源性能 (对比基线)"""
        logger.info("=" * 80)
        logger.info(f"对比测试: 默认数据源 ({max_workers} 线程)")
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

            if elapsed_since_last >= 5:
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
                code, source, df, error = future.result()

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
                executor.submit(self.fetch_with_default, code, start_date, end_date): code
                for code in stock_codes
            }

            for future in as_completed(futures):
                process_result(future)

        elapsed = time.time() - start_time

        logger.success("=" * 80)
        logger.success("对比测试完成!")
        logger.success(f"总耗时: {elapsed:.2f} 秒 ({elapsed/60:.2f} 分钟)")
        logger.success(f"平均速度: {len(stock_codes)/elapsed:.2f} 股/秒")
        logger.success(f"成功: {success_count}/{len(stock_codes)} ({success_count/len(stock_codes)*100:.1f}%)")
        logger.success("=" * 80)

        return {
            'elapsed': elapsed,
            'success_count': success_count,
            'failed_count': failed_count
        }


def main():
    """主函数"""
    logger.info("=" * 80)
    logger.info("批量数据源性能测试")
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

    # 测试 1: 混合数据源
    logger.info("\n\n")
    logger.info("#" * 80)
    logger.info("# 测试 1: 混合数据源 (Tencent + EastMoney)")
    logger.info("#" * 80)
    mixed_result = tester.test_mixed_sources(stock_codes, start_date, end_date, max_workers)

    # 测试 2: 默认数据源 (对比)
    logger.info("\n\n")
    logger.info("#" * 80)
    logger.info("# 测试 2: 默认数据源 (基线对比)")
    logger.info("#" * 80)
    #default_result = tester.test_default_source(stock_codes, start_date, end_date, max_workers)

    # 总结对比
    logger.info("\n\n")
    logger.info("#" * 80)
    logger.info("# 性能对比总结")
    logger.info("#" * 80)
    logger.info("")
    logger.info(f"{'方式':<20} {'耗时(秒)':<12} {'成功率':<12} {'速度(股/秒)':<15}")
    logger.info("-" * 80)
    logger.info(f"{'混合数据源':<20} {mixed_result['elapsed']:<12.2f} "
                f"{mixed_result['success_count']/test_count*100:<12.1f}% "
                f"{test_count/mixed_result['elapsed']:<15.2f}")
    logger.info(f"{'默认数据源':<20} {default_result['elapsed']:<12.2f} "
                f"{default_result['success_count']/test_count*100:<12.1f}% "
                f"{test_count/default_result['elapsed']:<15.2f}")

    # 速度提升
    speedup = default_result['elapsed'] / mixed_result['elapsed'] if mixed_result['elapsed'] > 0 else 1
    if speedup > 1:
        logger.info("")
        logger.success(f"✓ 混合数据源比默认数据源快 {speedup:.2f}x")
    else:
        logger.info("")
        logger.warning(f"✗ 混合数据源比默认数据源慢 {1/speedup:.2f}x")

    logger.info("#" * 80)


if __name__ == "__main__":
    main()
