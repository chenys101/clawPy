#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 akshare 获取所有 A 股的上市日期信息
"""

import sqlite3
from pathlib import Path
from loguru import logger
import pandas as pd
from datetime import datetime

import akshare as ak

DB_PATH = "/workspace/stock_data.db"


def fetch_list_dates_from_akshare():
    """从 akshare 获取上市日期"""

    logger.info("="*80)
    logger.info("从 akshare 获取所有 A 股的上市日期")
    logger.info("="*80)

    all_stocks = []

    # 1. 获取上海市场股票
    logger.info("\n正在获取上海市场股票...")
    try:
        sh_stocks = ak.stock_info_sh_name_code()
        logger.success(f"上海市场: {len(sh_stocks)} 只股票")

        # 转换为统一格式
        sh_stocks['code'] = sh_stocks['证券代码'].apply(lambda x: f"{x}.SH")
        sh_stocks['name'] = sh_stocks['证券简称']
        sh_stocks['list_date'] = sh_stocks['上市日期']
        sh_stocks['market'] = 'sh'

        # 保留需要的列
        sh_stocks = sh_stocks[['code', 'name', 'list_date', 'market']]
        all_stocks.append(sh_stocks)
        logger.info(f"  示例: {sh_stocks.head(3).to_string(index=False)}")
    except Exception as e:
        logger.error(f"获取上海市场失败: {e}")

    # 2. 获取深圳市场股票
    logger.info("\n正在获取深圳市场股票...")
    try:
        sz_stocks = ak.stock_info_sz_name_code()
        logger.success(f"深圳市场: {len(sz_stocks)} 只股票")

        # 转换为统一格式
        sz_stocks['code'] = sz_stocks['A股代码'].apply(lambda x: f"{x}.SZ")
        sz_stocks['name'] = sz_stocks['A股简称']
        sz_stocks['list_date'] = sz_stocks['A股上市日期']
        sz_stocks['market'] = 'sz'

        # 保留需要的列
        sz_stocks = sz_stocks[['code', 'name', 'list_date', 'market']]
        all_stocks.append(sz_stocks)
        logger.info(f"  示例: {sz_stocks.head(3).to_string(index=False)}")
    except Exception as e:
        logger.error(f"获取深圳市场失败: {e}")

    # 3. 获取北京市场股票
    logger.info("\n正在获取北京市场股票...")
    try:
        bj_stocks = ak.stock_info_bj_name_code()
        logger.success(f"北京市场: {len(bj_stocks)} 只股票")

        # 转换为统一格式
        bj_stocks['code'] = bj_stocks['证券代码'].apply(lambda x: f"{x}.BJ")
        bj_stocks['name'] = bj_stocks['证券简称']
        bj_stocks['list_date'] = bj_stocks['上市日期']
        bj_stocks['market'] = 'bj'

        # 保留需要的列
        bj_stocks = bj_stocks[['code', 'name', 'list_date', 'market']]
        all_stocks.append(bj_stocks)
        logger.info(f"  示例: {bj_stocks.head(3).to_string(index=False)}")
    except Exception as e:
        logger.error(f"获取北京市场失败: {e}")

    # 4. 合并所有市场数据
    if all_stocks:
        df_all = pd.concat(all_stocks, ignore_index=True)
        logger.success(f"\n总共获取 {len(df_all)} 只股票的上市日期信息")

        # 统计各市场数量
        logger.info("各市场统计:")
        for market in ['sh', 'sz', 'bj']:
            count = len(df_all[df_all['market'] == market])
            logger.info(f"  {market.upper()}: {count} 只")

        # 检查上市日期完整性
        has_list_date = df_all['list_date'].notna() & (df_all['list_date'] != '')
        logger.success(f"有上市日期: {has_list_date.sum()}/{len(df_all)} ({has_list_date.sum()/len(df_all)*100:.1f}%)")

        # 显示上市日期分布
        if has_list_date.sum() > 0:
            df_all['list_date_dt'] = pd.to_datetime(df_all['list_date'])
            df_sorted = df_all[has_list_date].sort_values('list_date_dt')

            logger.info(f"\n最早上市: {df_sorted.iloc[0]['name']} ({df_sorted.iloc[0]['list_date']})")
            logger.info(f"最晚上市: {df_sorted.iloc[-1]['name']} ({df_sorted.iloc[-1]['list_date']})")

            # 最近上市股票
            logger.info(f"\n最近上市的前10只股票:")
            for _, row in df_sorted.tail(10).iterrows():
                logger.info(f"  {row['code']} | {row['name']} | {row['list_date']}")

    else:
        logger.error("未能获取到任何股票数据!")
        return

    # 5. 保存到数据库
    logger.info("\n正在更新数据库...")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    updated = 0
    inserted = 0

    for _, row in df_all.iterrows():
        code = row['code']
        name = row['name']
        list_date = row['list_date']
        market = row['market']

        try:
            # 检查股票是否存在
            cursor.execute("SELECT code FROM stock_info WHERE code = ?", (code,))
            exists = cursor.fetchone()

            if exists:
                # 更新
                cursor.execute("""
                    UPDATE stock_info
                    SET list_date = ?, market = ?
                    WHERE code = ?
                """, (list_date, market, code))
                if cursor.rowcount > 0:
                    updated += 1
            else:
                # 插入
                now = datetime.now().isoformat()
                cursor.execute("""
                    INSERT INTO stock_info (code, name, list_date, market, industry, updated_at)
                    VALUES (?, ?, ?, ?, NULL, ?)
                """, (code, name, list_date, market, now))
                inserted += 1
        except Exception as e:
            logger.error(f"保存 {code} 失败: {e}")

    conn.commit()
    conn.close()

    logger.success(f"更新完成! 更新: {updated}, 新增: {inserted}")

    # 6. 显示数据库统计
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) FROM stock_info")
    total = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM stock_info WHERE list_date IS NOT NULL AND list_date != ''")
    has_list_date = cursor.fetchone()[0]

    logger.success(f"\n数据库统计:")
    logger.success(f"  总股票数: {total}")
    logger.success(f"  有上市日期: {has_list_date} ({has_list_date/total*100:.1f}%)")

    conn.close()

    logger.success("\n上市日期补充完成!")


if __name__ == "__main__":
    fetch_list_dates_from_akshare()
