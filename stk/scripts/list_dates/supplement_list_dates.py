#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
补充股票的上市日期信息
使用多线程优化拉取速度
"""

import sys
from pathlib import Path
from loguru import logger
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
import time
from typing import Dict, List, Tuple

# 添加 py_workspace 到路径
sys.path.insert(0, str(Path(__file__).parent / "py_workspace"))

from core.config import DB_PATH, MAX_WORKERS

import akshare as ak


class ListDateFetcher:
    """上市日期补充器"""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.stats = {
            'success': 0,
            'failed': 0,
            'skipped': 0,
            'start_time': None
        }

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.spot_data = None  # 缓存行情数据
        self.spot_data_lock = threading.Lock()
        self.stats = {
            'success': 0,
            'failed': 0,
            'skipped': 0,
            'start_time': None
        }

    def _load_spot_data(self):
        """加载东方财富实时行情数据（包含上市日期）"""
        with self.spot_data_lock:
            if self.spot_data is not None:
                return self.spot_data

        logger.info("正在加载东方财富实时行情数据（包含上市日期）...")
        try:
            # stock_zh_a_spot_em 包含上市日期等基本信息
            self.spot_data = ak.stock_zh_a_spot_em()
            logger.success(f"成功加载 {len(self.spot_data)} 只股票的实时行情数据")
            return self.spot_data
        except Exception as e:
            logger.error(f"加载实时行情数据失败: {e}")
            return None

    def fetch_single_list_date(self, code: str, name: str, max_retries: int = 3) -> Tuple[str, str, str]:
        """
        获取单只股票的上市日期

        优先从实时行情数据中获取，失败后使用个股详情接口

        Returns:
            (code, name, list_date_str) list_date_str 为空表示失败
        """
        # 转换代码格式 (000001.SZ -> 000001)
        code_short = code.replace('.SH', '').replace('.SZ', '').replace('.BJ', '')

        # 方法1: 从缓存的实时行情数据中获取
        spot_data = self._load_spot_data()
        if spot_data is not None:
            try:
                # 查找对应股票（股票代码可能在代码列或名称列）
                # 检查不同的列名
                possible_code_cols = ['代码', 'code', '股票代码', 'symbol']
                found = None
                for col in possible_code_cols:
                    if col in spot_data.columns:
                        match = spot_data[spot_data[col] == code_short]
                        if not match.empty:
                            found = match.iloc[0]
                            break

                if found is not None:
                    # 查找上市日期列
                    possible_date_cols = ['上市日期', 'list_date', 'listing_date', 'ipo_date']
                    list_date = None
                    for date_col in possible_date_cols:
                        if date_col in found.index:
                            date_val = str(found[date_col])
                            if date_val and date_val != 'nan':
                                # 格式化日期
                                if len(date_val) == 8:  # YYYYMMDD
                                    list_date = f"{date_val[:4]}-{date_val[4:6]}-{date_val[6:8]}"
                                elif len(date_val) == 10:  # YYYY-MM-DD
                                    list_date = date_val
                                break

                    if list_date:
                        with self.lock:
                            self.stats['success'] += 1
                            logger.info(f"[{code}] {name} 上市日期: {list_date} (从行情数据)")
                        return (code, name, list_date)

            except Exception as e:
                with self.lock:
                    logger.debug(f"[{code}] 从行情数据获取失败: {e}")

        # 方法2: 重试机制 - 使用个股详情接口
        for retry in range(max_retries):
            try:
                # 添加延迟避免请求过快
                time.sleep(0.5)

                # 调用 akshare 获取股票基本信息
                info = ak.stock_individual_info_em(symbol=code_short)

                # 查找上市日期
                list_date = None
                for idx, row in info.iterrows():
                    item_str = str(row['item'])
                    if '上市日期' in item_str or '发行日期' in item_str:
                        list_date_str = str(row['value'])
                        # 格式化日期 (YYYY-MM-DD)
                        if len(list_date_str) == 8:  # YYYYMMDD
                            list_date = f"{list_date_str[:4]}-{list_date_str[4:6]}-{list_date_str[6:8]}"
                        elif len(list_date_str) == 10:  # YYYY-MM-DD
                            list_date = list_date_str
                        break

                if list_date:
                    with self.lock:
                        self.stats['success'] += 1
                        logger.info(f"[{code}] {name} 上市日期: {list_date} (从个股详情)")
                    return (code, name, list_date)
                else:
                    with self.lock:
                        logger.warning(f"[{code}] {name} 未找到上市日期 (重试 {retry+1}/{max_retries})")

            except Exception as e:
                error_msg = str(e)
                with self.lock:
                    if retry < max_retries - 1:
                        logger.warning(f"[{code}] 获取失败 (重试 {retry+1}/{max_retries}): {error_msg[:50]}...")
                    else:
                        self.stats['failed'] += 1
                        logger.error(f"[{code}] 获取失败: {error_msg[:100]}")

                # 最后一次重试失败前才等待
                if retry < max_retries - 1:
                    time.sleep(1 + retry)  # 递增延迟

        # 所有方法都失败
        with self.lock:
            self.stats['failed'] += 1
        return (code, name, '')

    def fetch_list_dates_threaded(self, stocks: List[Tuple[str, str]]) -> Dict[str, str]:
        """
        使用多线程批量获取上市日期

        Args:
            stocks: [(code, name), ...] 股票列表

        Returns:
            {code: list_date, ...}
        """
        logger.info(f"开始获取 {len(stocks)} 只股票的上市日期 (多线程, {MAX_WORKERS} 线程)")
        self.stats['start_time'] = time.time()

        list_dates = {}

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # 提交所有任务
            future_to_code = {
                executor.submit(self.fetch_single_list_date, code, name): (code, name)
                for code, name in stocks
            }

            # 收集结果
            completed = 0
            for future in as_completed(future_to_code):
                code, name = future_to_code[future]
                try:
                    result_code, result_name, list_date = future.result()
                    if list_date:
                        list_dates[result_code] = list_date
                except Exception as e:
                    with self.lock:
                        self.stats['failed'] += 1
                    logger.error(f"[{code}] 处理结果异常: {e}")

                completed += 1
                if completed % 50 == 0 or completed == len(stocks):
                    elapsed = time.time() - self.stats['start_time']
                    speed = completed / elapsed if elapsed > 0 else 0
                    logger.info(f"进度: {completed}/{len(stocks)} ({completed/len(stocks)*100:.1f}%) - "
                              f"速度: {speed:.1f} 只/秒 - "
                              f"成功: {self.stats['success']}, 失败: {self.stats['failed']}")

        elapsed = time.time() - self.stats['start_time']
        logger.success(f"获取完成! 总耗时: {elapsed:.1f}秒, 平均速度: {len(stocks)/elapsed:.1f} 只/秒")

        return list_dates

    def update_database(self, list_dates: Dict[str, str]):
        """更新数据库中的上市日期"""
        logger.info(f"开始更新数据库中 {len(list_dates)} 只股票的上市日期...")

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        updated = 0
        for code, list_date in list_dates.items():
            try:
                cursor.execute("""
                    UPDATE stock_info
                    SET list_date = ?
                    WHERE code = ?
                """, (list_date, code))
                updated += 1
            except Exception as e:
                logger.error(f"更新 {code} 失败: {e}")

        conn.commit()
        conn.close()

        logger.success(f"成功更新 {updated} 只股票的上市日期")

    def run(self):
        """执行上市日期补充任务"""
        logger.info("="*80)
        logger.info("开始补充股票上市日期信息")
        logger.info("="*80)

        # 1. 从数据库获取股票列表
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT code, name FROM stock_info ORDER BY code")
        stocks = cursor.fetchall()
        conn.close()

        logger.info(f"数据库中共有 {len(stocks)} 只股票")

        # 2. 筛选需要获取上市日期的股票（list_date 为空）
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT code, name FROM stock_info WHERE list_date IS NULL OR list_date = '' OR list_date = 'nan' ORDER BY code")
        need_fetch_stocks = cursor.fetchall()
        conn.close()

        logger.info(f"需要补充上市日期的股票: {len(need_fetch_stocks)} 只")

        if not need_fetch_stocks:
            logger.success("所有股票的上市日期已完整,无需补充!")
            return

        # 3. 多线程获取上市日期
        list_dates = self.fetch_list_dates_threaded(need_fetch_stocks)

        # 4. 更新数据库
        if list_dates:
            self.update_database(list_dates)

        # 5. 最终统计
        logger.success("="*80)
        logger.info("上市日期补充完成!")
        logger.info(f"  处理总数: {len(need_fetch_stocks)}")
        logger.info(f"  成功: {self.stats['success']}")
        logger.info(f"  失败: {self.stats['failed']}")
        logger.info(f"  成功率: {self.stats['success']/len(need_fetch_stocks)*100:.2f}%")
        logger.info(f"  耗时: {time.time() - self.stats['start_time']:.1f}秒")

        # 6. 显示数据库统计
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM stock_info WHERE list_date IS NOT NULL AND list_date != '' AND list_date != 'nan'")
        has_list_date = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM stock_info")
        total = cursor.fetchone()[0]
        conn.close()

        logger.info(f"\n数据库统计:")
        logger.info(f"  有上市日期: {has_list_date}/{total} ({has_list_date/total*100:.1f}%)")

        logger.success("="*80)


def main():
    """主函数"""
    fetcher = ListDateFetcher()
    fetcher.run()


if __name__ == "__main__":
    main()
