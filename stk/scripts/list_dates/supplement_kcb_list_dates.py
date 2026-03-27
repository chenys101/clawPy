#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
补充科创板股票的上市日期
"""

import sqlite3
from pathlib import Path
from loguru import logger
import pandas as pd
from datetime import datetime

import akshare as ak

DB_PATH = "/workspace/stock_data.db"


def supplement_kcb_list_dates():
    """补充科创板上市日期"""

    logger.info("="*80)
    logger.info("补充科创板股票的上市日期")
    logger.info("="*80)

    # 1. 查询数据库中上市日期为空的科创板股票
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("""
        SELECT code, name
        FROM stock_info
        WHERE code LIKE '688%'
        AND (list_date IS NULL OR list_date = '' OR list_date = 'nan')
        ORDER BY code
    """)
    need_update = cursor.fetchall()

    logger.info(f"需要补充上市日期的科创板股票: {len(need_update)} 只")

    if not need_update:
        logger.success("所有科创板股票的上市日期已完整!")
        conn.close()
        return

    # 2. 从 akshare 获取新股发行数据（包含科创板）
    logger.info("\n正在从 akshare 获取新股发行数据...")
    try:
        ipo_data = ak.stock_new_ipo_cninfo()
        logger.success(f"获取到 {len(ipo_data)} 条新股发行记录")

        # 筛选科创板股票
        kcb_ipo = ipo_data[ipo_data['证劵代码'].astype(str).str.startswith('688')]

        # 只保留已上市的数据（上市日期不为NaT）
        kcb_ipo = kcb_ipo[kcb_ipo['上市日期'].notna()]

        logger.success(f"其中科创板已上市股票: {len(kcb_ipo)} 只")

        # 构建代码到上市日期的映射
        list_date_map = {}
        for _, row in kcb_ipo.iterrows():
            code = str(row['证劵代码'])
            name = row['证券简称']
            list_date = row['上市日期']

            # 转换日期格式
            if pd.notna(list_date):
                if hasattr(list_date, 'strftime'):
                    list_date_str = list_date.strftime('%Y-%m-%d')
                else:
                    list_date_str = str(list_date)[:10]
                list_date_map[code] = list_date_str

        logger.info(f"构建了 {len(list_date_map)} 只科创板股票的上市日期映射")

    except Exception as e:
        logger.error(f"获取科创板上市日期失败: {e}")
        conn.close()
        return

    # 3. 更新数据库
    logger.info("\n正在更新数据库...")
    updated = 0
    not_found = []

    for code, name in need_update:
        code_short = code.replace('.SH', '')

        if code_short in list_date_map:
            list_date = list_date_map[code_short]
            try:
                cursor.execute("""
                    UPDATE stock_info
                    SET list_date = ?
                    WHERE code = ?
                """, (list_date, code))
                if cursor.rowcount > 0:
                    updated += 1
                    logger.info(f"  {code} | {name} | {list_date}")
            except Exception as e:
                logger.error(f"更新 {code} 失败: {e}")
        else:
            not_found.append((code, name))

    conn.commit()
    conn.close()

    logger.success(f"\n更新完成! 成功更新 {updated} 只股票")

    if not_found:
        logger.warning(f"\n未找到上市日期的股票 (共 {len(not_found)} 只):")
        for code, name in not_found[:10]:
            logger.warning(f"  {code} | {name}")
        if len(not_found) > 10:
            logger.warning(f"  ... 还有 {len(not_found)-10} 只")

    # 4. 显示最终统计
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM stock_info")
    total = cursor.fetchone()[0]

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

    logger.success(f"\n数据库统计:")
    logger.success(f"  总股票数: {total}")
    logger.success(f"  有上市日期: {all_has_date} ({all_has_date/total*100:.1f}%)")
    logger.success(f"  科创板总数: {kcb_total}")
    logger.success(f"  科创板有上市日期: {kcb_has_date} ({kcb_has_date/kcb_total*100 if kcb_total > 0 else 0:.1f}%)")

    conn.close()

    logger.success("\n科创板上市日期补充完成!")


if __name__ == "__main__":
    supplement_kcb_list_dates()
