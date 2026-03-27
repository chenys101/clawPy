#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从历史数据推断科创板股票的上市日期
"""

import sqlite3
from pathlib import Path
from loguru import logger
from datetime import datetime

DB_PATH = "/workspace/stock_data.db"


def infer_kcb_list_dates_from_history():
    """从历史数据推断科创板上市日期"""

    logger.info("="*80)
    logger.info("从历史数据推断科创板上市日期")
    logger.info("="*80)

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # 1. 查询没有上市日期但有历史数据的科创板股票
    logger.info("\n正在查询科创板历史数据...")
    cursor.execute("""
        SELECT si.code, si.name, MIN(dq.trade_date) as first_trade_date, COUNT(dq.trade_date) as record_count
        FROM stock_info si
        LEFT JOIN daily_quotes dq ON si.code = dq.code
        WHERE si.code LIKE '688%'
        AND (si.list_date IS NULL OR si.list_date = '' OR si.list_date = 'nan')
        GROUP BY si.code
        HAVING record_count > 0
        ORDER BY si.code
        LIMIT 20
    """)
    results = cursor.fetchall()

    if results:
        logger.info(f"找到 {len(results)} 只有历史数据的科创板股票:")
        for code, name, first_date, count in results:
            logger.info(f"  {code} | {name} | 首个交易日: {first_date} | 记录数: {count}")
    else:
        logger.info("没有找到有历史数据的科创板股票")

    # 2. 批量更新所有有历史数据的科创板股票
    logger.info("\n正在批量更新...")
    cursor.execute("""
        UPDATE stock_info
        SET list_date = (
            SELECT MIN(trade_date)
            FROM daily_quotes
            WHERE daily_quotes.code = stock_info.code
        )
        WHERE code LIKE '688%'
        AND (list_date IS NULL OR list_date = '' OR list_date = 'nan')
        AND code IN (
            SELECT DISTINCT code FROM daily_quotes
        )
    """)
    updated = cursor.rowcount
    logger.success(f"更新了 {updated} 只科创板股票")

    conn.commit()

    # 3. 显示统计
    cursor.execute("""
        SELECT COUNT(*) FROM stock_info
        WHERE code LIKE '688%'
        AND list_date IS NOT NULL AND list_date != '' AND list_date != 'nan'
    """)
    kcb_has_date = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM stock_info
        WHERE code LIKE '688%'
    """)
    kcb_total = cursor.fetchone()[0]

    cursor.execute("""
        SELECT COUNT(*) FROM stock_info
        WHERE list_date IS NOT NULL AND list_date != '' AND list_date != 'nan'
    """)
    all_has_date = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM stock_info")
    total = cursor.fetchone()[0]

    logger.success(f"\n数据库统计:")
    logger.success(f"  总股票数: {total}")
    logger.success(f"  有上市日期: {all_has_date} ({all_has_date/total*100:.1f}%)")
    logger.success(f"  科创板总数: {kcb_total}")
    logger.success(f"  科创板有上市日期: {kcb_has_date} ({kcb_has_date/kcb_total*100 if kcb_total > 0 else 0:.1f}%)")

    # 4. 显示没有上市日期的科创板股票
    cursor.execute("""
        SELECT code, name FROM stock_info
        WHERE code LIKE '688%'
        AND (list_date IS NULL OR list_date = '' OR list_date = 'nan')
        ORDER BY code
        LIMIT 20
    """)
    no_date_stocks = cursor.fetchall()

    if no_date_stocks:
        logger.warning(f"\n没有上市日期的科创板股票 (共 {len(no_date_stocks)} 只):")
        for code, name in no_date_stocks:
            logger.warning(f"  {code} | {name}")

    conn.close()

    logger.success("\n科创板上市日期推断完成!")


if __name__ == "__main__":
    infer_kcb_list_dates_from_history()
