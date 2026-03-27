#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
批量计算历史RPS数据或当天RPS数据

支持两种模式：
1. 历史数据模式：计算指定日期范围内每个交易日的RPS
2. 当天计算模式：计算最新日期的RPS

使用方法：
    # 计算当天RPS（默认）
    python3 calculate_historical_rps.py --mode daily

    # 计算历史RPS（过去一年）
    python3 calculate_historical_rps.py --mode historical

    # 指定日期范围计算历史RPS
    python3 calculate_historical_rps.py --mode historical --start-date 2025-01-01 --end-date 2025-12-31

    # 指定周期
    python3 calculate_historical_rps.py --mode daily --periods 60,120,250
"""

import sys
import argparse
from pathlib import Path
from datetime import datetime, timedelta
from loguru import logger

# 添加父目录到路径以导入core模块
current_dir = Path(__file__).parent
project_root = current_dir.parent.parent
sys.path.insert(0, str(project_root))

from core.rps import RPSCalculator
from core.config import DB_PATH, LOG_PATH


def setup_logger():
    """配置日志"""
    log_path = Path(LOG_PATH)
    log_path.mkdir(parents=True, exist_ok=True)

    logger.add(
        log_path / "rps_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="30 days",
        encoding="utf-8"
    )
    logger.add(
        log_path / "rps_latest.log",
        rotation="10 MB",
        encoding="utf-8"
    )


def calculate_daily_rps(periods: list, end_date: str = None):
    """
    计算当天RPS数据

    Args:
        periods: RPS周期列表，如[60, 120, 250]
        end_date: 结束日期，默认为最新日期
    """
    logger.info("=" * 80)
    logger.info("当天RPS计算模式")
    logger.info(f"开始时间: {datetime.now()}")
    logger.info("=" * 80)

    calculator = RPSCalculator(db_path=DB_PATH)

    # 如果未指定日期，使用最新日期
    if end_date is None:
        end_date = datetime.now().strftime("%Y-%m-%d")

    logger.info(f"计算日期: {end_date}")
    logger.info(f"计算周期: {periods}")

    try:
        results = {}
        for period in periods:
            logger.info(f"\n计算 {period}日 RPS...")

            df = calculator.calculate_all_stocks_rps(period=period, end_date=end_date)

            if not df.empty:
                # 保存到数据库
                calculator.save_rps_to_db(df, period=period, end_date=end_date)
                results[period] = df

                # 统计信息
                high_rps_count = len(df[df['rps'] >= 80])
                excellent_rps_count = len(df[df['rps'] >= 90])

                logger.info(f"  总股票数: {len(df)}")
                logger.info(f"  RPS >= 80: {high_rps_count} 只")
                logger.info(f"  RPS >= 90: {excellent_rps_count} 只")

        # 显示结果
        logger.info("\n" + "=" * 80)
        logger.info("计算结果汇总")
        logger.info("=" * 80)

        for period, df in results.items():
            if not df.empty:
                top_stocks = df.head(10)
                logger.info(f"\n{period}日 RPS 前10名:")
                logger.info(f"{'排名':<6}{'代码':<12}{'RPS':<8}{'涨跌幅(%)'}")
                logger.info("-" * 40)
                for _, row in top_stocks.iterrows():
                    logger.info(f"{int(row['rank']):<6}{row['code']:<12}{row['rps']:<8.2f}{row['change_pct']:>8.2f}")

        logger.info("\n" + "=" * 80)
        logger.success(f"当天RPS计算完成! 结束时间: {datetime.now()}")
        logger.info("=" * 80)

    except Exception as e:
        logger.error(f"当天RPS计算失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)


def calculate_historical_rps(periods: list, start_date: str = None, end_date: str = None):
    """
    批量计算历史RPS数据

    Args:
        periods: RPS周期列表，如[60, 120, 250]
        start_date: 开始日期，默认为一年前
        end_date: 结束日期，默认为最新日期
    """
    logger.info("=" * 80)
    logger.info("历史RPS计算模式")
    logger.info(f"开始时间: {datetime.now()}")
    logger.info("=" * 80)

    calculator = RPSCalculator(db_path=DB_PATH)

    # 如果未指定日期范围，计算过去一年
    if end_date is None:
        end_date = datetime.now().strftime("%Y-%m-%d")
    if start_date is None:
        start_date = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")

    logger.info(f"计算日期范围: {start_date} ~ {end_date}")
    logger.info(f"计算周期: {periods}")

    try:
        results = calculator.calculate_historical_rps(
            periods=periods,
            start_date=start_date,
            end_date=end_date,
            save_to_db=True
        )

        # 统计结果
        logger.info("\n" + "=" * 80)
        logger.info("计算结果统计")
        logger.info("=" * 80)

        for period, df in results.items():
            if not df.empty:
                unique_dates = df['end_date'].nunique()
                unique_stocks = df['code'].nunique()
                high_rps_avg = df[df['rps'] >= 80].groupby('end_date').size().mean()
                logger.info(f"\n{period}日 RPS:")
                logger.info(f"  交易日数量: {unique_dates}")
                logger.info(f"  股票数量: {unique_stocks}")
                logger.info(f"  平均每日RPS>=80的股票数: {high_rps_avg:.1f}")

        logger.info("\n" + "=" * 80)
        logger.success(f"历史RPS计算完成! 结束时间: {datetime.now()}")
        logger.info("=" * 80)

    except Exception as e:
        logger.error(f"历史RPS计算失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        sys.exit(1)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(
        description="RPS计算工具 - 支持当天计算和历史批量计算",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  # 计算当天RPS
  python3 calculate_historical_rps.py --mode daily

  # 计算历史RPS（过去一年）
  python3 calculate_historical_rps.py --mode historical

  # 指定日期范围
  python3 calculate_historical_rps.py --mode historical --start-date 2025-01-01 --end-date 2025-12-31

  # 指定周期
  python3 calculate_historical_rps.py --mode daily --periods 60,120,250
        """
    )

    parser.add_argument(
        "--mode",
        type=str,
        choices=["daily", "historical"],
        default="daily",
        help="计算模式: daily(当天) 或 historical(历史批量)"
    )

    parser.add_argument(
        "--periods",
        type=str,
        default="60,120,250",
        help="RPS周期，逗号分隔，如: 60,120,250"
    )

    parser.add_argument(
        "--start-date",
        type=str,
        help="开始日期 (YYYY-MM-DD)，仅历史模式有效"
    )

    parser.add_argument(
        "--end-date",
        type=str,
        help="结束日期 (YYYY-MM-DD)"
    )

    args = parser.parse_args()

    # 配置日志
    setup_logger()

    # 解析周期参数
    periods = [int(p.strip()) for p in args.periods.split(",")]

    logger.info(f"运行参数: mode={args.mode}, periods={periods}, start_date={args.start_date}, end_date={args.end_date}")

    # 根据模式执行计算
    if args.mode == "daily":
        calculate_daily_rps(periods=periods, end_date=args.end_date)
    else:  # historical
        calculate_historical_rps(periods=periods, start_date=args.start_date, end_date=args.end_date)

    # 显示使用示例
    logger.info("\n" + "=" * 80)
    logger.info("数据查询示例")
    logger.info("=" * 80)
    logger.info("1. 查看某只股票的RPS趋势:")
    logger.info('   python3 -c "from core.rps import RPSCalculator; calc = RPSCalculator(); print(calc.get_historical_rps(\'000001.SZ\', 120, 30))"')
    logger.info("\n2. 查询某日期的所有股票RPS:")
    logger.info('   python3 -c "import sqlite3, pandas as pd; conn = sqlite3.connect(\'/workspace/stock_data.db\'); df = pd.read_sql_query(\'SELECT * FROM rps_values WHERE period=120 AND end_date=\\\"2026-03-13\\\" ORDER BY rps DESC LIMIT 10\', conn); print(df)"')
    logger.info("\n3. 查询RPS>=90的股票:")
    logger.info('   python3 -c "import sqlite3, pandas as pd; conn = sqlite3.connect(\'/workspace/stock_data.db\'); df = pd.read_sql_query(\'SELECT * FROM rps_values WHERE period=120 AND rps>=90 ORDER BY rps DESC\', conn); print(df)"')


if __name__ == "__main__":
    main()
