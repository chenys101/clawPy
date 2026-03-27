#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
每日拉取行情数据
功能：
1. 从数据库读取股票列表
2. 拉取当日行情数据
3. 保存到 daily_quotes 表
"""

import sys
from pathlib import Path
from loguru import logger
from datetime import datetime, timedelta
import sqlite3
import time

# 添加 py_workspace 到路径
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))

from core.fetcher import StockDataFetcher
from core.config import DB_PATH, MAX_WORKERS


def load_stock_list_from_db():
    """
    从数据库加载股票列表
    """
    logger.info("从数据库读取股票列表...")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # 查询所有股票代码
        cursor.execute("SELECT code, name FROM stock_info")
        stocks = cursor.fetchall()

        if not stocks:
            logger.error("数据库中没有股票列表，请先运行批量数据获取脚本")
            return None

        stock_codes = [code for code, name in stocks]
        logger.success(f"读取到 {len(stock_codes)} 只股票")

        return stock_codes

    except Exception as e:
        logger.error(f"读取数据库失败: {e}")
        return None
    finally:
        conn.close()


def fetch_daily_quotes(target_date=None):
    """
    拉取每日行情数据

    Args:
        target_date: 目标日期 (YYYY-MM-DD)，默认为今天
    """
    logger.info("="*80)
    logger.info("开始每日行情数据拉取任务")
    logger.info("="*80)

    # 设置日期
    if not target_date:
        target_date = datetime.now().strftime("%Y-%m-%d")

    logger.info(f"目标日期: {target_date}")

    # 1. 从数据库读取股票列表
    logger.info("\n步骤 1: 读取股票列表")
    logger.info("-"*80)
    stock_codes = load_stock_list_from_db()

    if not stock_codes:
        logger.error("无法获取股票列表，请先运行 fetch_stock_list_weekly.py")
        return False

    # 2. 检查数据库最新日期
    logger.info("\n步骤 2: 检查数据状态")
    logger.info("-"*80)
    fetcher = StockDataFetcher(db_path=DB_PATH)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    try:
        # 查询所有按年分表
        cursor.execute("""
            SELECT name FROM sqlite_master
            WHERE type='table' AND name LIKE 'daily_quotes_%'
            ORDER BY name DESC
        """)
        year_tables = [row[0] for row in cursor.fetchall()]

        if year_tables:
            # 从各个年份表中查询最新日期
            latest_date = None
            for table in year_tables:
                cursor.execute(f"SELECT MAX(trade_date) FROM {table}")
                table_latest = cursor.fetchone()[0]
                if table_latest and (latest_date is None or table_latest > latest_date):
                    latest_date = table_latest

            # 查询当天是否已有数据
            target_year = int(target_date.split('-')[0])
            target_table = f"daily_quotes_{target_year}"
            existing_count = 0

            if target_table in year_tables:
                cursor.execute(f"SELECT COUNT(*) FROM {target_table} WHERE trade_date = ?", (target_date,))
                existing_count = cursor.fetchone()[0]
        else:
            latest_date = None
            existing_count = 0

        if latest_date:
            logger.info(f"数据库最新日期: {latest_date}")
        else:
            logger.info("数据库为空")

        if existing_count > 0:
            logger.warning(f"日期 {target_date} 已有 {existing_count} 条记录")
            logger.info("数据将进行更新或追加")

    except Exception as e:
        logger.warning(f"检查数据库状态失败: {e}")
    finally:
        conn.close()

    # 3. 拉取行情数据
    logger.info(f"\n步骤 3: 拉取 {target_date} 的行情数据")
    logger.info("-"*80)
    logger.info(f"并发线程数: {MAX_WORKERS}")
    logger.info(f"预计处理时间: 约 {len(stock_codes) / MAX_WORKERS / 10:.1f} 分钟 (假设 10 股/秒)")

    # 判断是否需要调整开始日期
    start_date = target_date
    end_date = target_date

    # 如果目标是今天且是周末，可能没有行情，自动向前查找最近交易日
    target_dt = datetime.strptime(target_date, "%Y-%m-%d")
    if target_dt.weekday() >= 5:  # 周六或周日
        logger.warning("目标日期是周末，自动向前查找最近交易日")
        # 向前查找最近的周一至周五
        while target_dt.weekday() >= 5:
            target_dt = target_dt - timedelta(days=1)
        start_date = target_dt.strftime("%Y-%m-%d")
        end_date = start_date
        logger.info(f"调整日期为: {start_date}")

    # 记录开始时间
    start_time = time.time()

    quotes_data = fetcher.fetch_daily_quotes(
        stock_codes,
        start_date=start_date,
        end_date=end_date,
        use_thread=True
    )

    # 计算耗时
    elapsed_time = time.time() - start_time
    success_count = len(quotes_data)
    speed = success_count / elapsed_time if elapsed_time > 0 else 0

    # 4. 保存行情数据
    logger.info(f"\n步骤 4: 保存行情数据")
    logger.info("-"*80)
    saved_count = fetcher.save_daily_quotes(quotes_data)
    failed_count = len(stock_codes) - saved_count

    logger.success(f"成功保存 {success_count} 只股票的行情数据")
    if failed_count > 0:
        logger.warning(f"失败 {failed_count} 只股票")

    # 5. 记录日志
    logger.info(f"\n步骤 5: 记录抓取日志")
    logger.info("-"*80)
    fetch_date = target_date
    fetcher.save_fetch_log(fetch_date, len(stock_codes), saved_count, failed_count)
    logger.success("抓取日志已保存")

    # 6. 显示统计信息
    logger.info("\n" + "="*80)
    logger.info("每日行情拉取完成")
    logger.info("="*80)
    logger.info(f"目标日期: {target_date}")
    logger.info(f"股票数量: {len(stock_codes)}")
    logger.info(f"成功获取: {saved_count}")
    logger.info(f"获取失败: {failed_count}")
    logger.info(f"成功率: {saved_count/len(stock_codes)*100:.2f}%")
    logger.info(f"总耗时: {elapsed_time:.1f} 秒 ({elapsed_time/60:.1f} 分钟)")
    logger.info(f"处理速度: {speed:.1f} 股票/秒 ({speed*60:.1f} 股票/分钟)")

    return saved_count > 0


def main():
    """主函数"""
    # 配置日志
    logger.remove()

    # 控制台日志
    logger.add(
        sys.stdout,
        level="INFO",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    )

    # 文件日志 - 限制大小 10MB，保留 5 个备份
    log_file_path = "/workspace/logs/daily_fetcher.log"
    logger.add(
        log_file_path,
        level="INFO",
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>",
        rotation="10 MB",
        retention=5,
        encoding="utf-8"
    )

    logger.info(f"执行时间: {datetime.now()}")

    # 执行任务（默认获取今天的行情）
    success = fetch_daily_quotes()

    if success:
        logger.success("\n✓ 每日行情拉取成功！")
        logger.info("\n建议：")
        logger.info("  - 将此脚本设置为每日定时任务（如每天 18:00）")
        logger.info("  - 确保数据库中有股票列表（运行批量数据获取脚本初始化）")
    else:
        logger.error("\n✗ 每日行情拉取失败！")
        sys.exit(1)


if __name__ == "__main__":
    main()
