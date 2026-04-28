#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
RPS（Relative Price Strength）相对价格强度计算模块
基于陶博士2006的RPS计算方法

RPS计算公式：
    RPS = 100 × (总股票数 - 排名 + 1) / 总股票数

陶博士常用周期：120日、250日
"""

import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from loguru import logger
from typing import List, Dict, Tuple, Optional
from pathlib import Path


class RPSCalculator:
    """RPS相对价格强度计算器"""
    
    def __init__(self, db_path: str = "/workspace/stock_data.db"):
        """
        初始化RPS计算器
        
        Args:
            db_path: 数据库路径
        """
        self.db_path = db_path
        
    def get_stock_price_data(self, code: str, days: int,
                            end_date: Optional[str] = None) -> Optional[pd.DataFrame]:
        """
        获取指定股票的历史价格数据

        Args:
            code: 股票代码
            days: 获取天数
            end_date: 结束日期（默认最新）

        Returns:
            包含价格数据的DataFrame，如果数据不足返回None
        """
        conn = sqlite3.connect(self.db_path)

        if end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")

        try:
            # 根据end_date确定需要查询的年表
            end_year = int(end_date[:4])

            # 计算可能需要查询的年份范围（考虑跨年情况）
            # 简单估算：向前追溯 days/250 年
            estimated_years = (days // 250) + 2  # 多加2年作为缓冲
            start_year = max(end_year - estimated_years, 2024)  # 假设最早数据从2024年开始

            # 动态构建UNION查询所有相关年表
            tables_to_query = []
            for year in range(start_year, end_year + 1):
                table_name = f"daily_quotes_{year}"
                # 检查表是否存在
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT name FROM sqlite_master
                    WHERE type='table' AND name=?
                """, (table_name,))
                if cursor.fetchone():
                    tables_to_query.append(table_name)

            # 如果没有找到任何年表，使用默认表
            if not tables_to_query:
                logger.warning(f"未找到按年分表，使用默认表 daily_quotes")
                query = """
                    SELECT trade_date, close_price
                    FROM daily_quotes
                    WHERE code = ? AND trade_date <= ?
                    ORDER BY trade_date DESC
                    LIMIT ?
                """
                df = pd.read_sql_query(query, conn, params=(code, end_date, days))
            else:
                # 构建UNION ALL查询
                union_parts = []
                for table in tables_to_query:
                    union_parts.append(f"""
                        SELECT trade_date, close_price
                        FROM {table}
                        WHERE code = ?
                    """)

                full_query = f"""
                    SELECT trade_date, close_price
                    FROM ({' UNION ALL '.join(union_parts)})
                    WHERE trade_date <= ?
                    ORDER BY trade_date DESC
                    LIMIT ?
                """

                # 参数：每个表一次code，再加上end_date和limit
                params = [code] * len(tables_to_query) + [end_date, days]
                df = pd.read_sql_query(full_query, conn, params=params)

            if len(df) >= days:
                return df.sort_values('trade_date')
            else:
                logger.warning(f"股票 {code} 数据不足 {days} 天，实际 {len(df)} 天")
                return None

        except Exception as e:
            logger.error(f"获取股票 {code} 价格数据失败: {e}")
            return None
        finally:
            conn.close()
    
    def calculate_period_change(self, code: str, period: int, 
                               end_date: Optional[str] = None) -> Optional[float]:
        """
        计算指定周期的涨跌幅
        
        Args:
            code: 股票代码
            period: 统计周期（天数）
            end_date: 结束日期（默认最新）
            
        Returns:
            涨跌幅百分比，如果数据不足返回None
        """
        df = self.get_stock_price_data(code, period, end_date)
        
        if df is None or len(df) < period:
            return None
        
        try:
            start_price = df.iloc[0]['close_price']
            end_price = df.iloc[-1]['close_price']
            
            if start_price <= 0:
                logger.warning(f"股票 {code} 起始价格异常: {start_price}")
                return None
            
            change_pct = (end_price - start_price) / start_price * 100
            return round(change_pct, 2)
            
        except Exception as e:
            logger.error(f"计算股票 {code} 涨跌幅失败: {e}")
            return None
    
    def calculate_all_stocks_rps(self, period: int, 
                                end_date: Optional[str] = None,
                                min_data_days: Optional[int] = None) -> pd.DataFrame:
        """
        计算所有股票的RPS值（优化版：使用 Pandas 一次性计算，消除 N+1 查询）
        
        Args:
            period: RPS统计周期（天数），如120、250
            end_date: 结束日期（默认最新）
            min_data_days: 最少数据天数要求（默认为period）
            
        Returns:
            包含所有股票RPS值的DataFrame
        """
        if min_data_days is None:
            min_data_days = period
        
        logger.info(f"开始计算 {period}日 RPS，截止日期: {end_date or '最新'}")
        
        conn = sqlite3.connect(self.db_path)
        try:
            if end_date is None:
                end_date = datetime.now().strftime("%Y-%m-%d")

            # 确定可能需要查询的表
            end_year = int(end_date[:4])
            estimated_years = (period // 250) + 2
            start_year = max(end_year - estimated_years, 2024)

            cursor = conn.cursor()
            cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table' AND name LIKE 'daily_quotes_%'
                ORDER BY name
            """)
            yearly_tables = [row[0] for row in cursor.fetchall()]

            tables_to_query = []
            if yearly_tables:
                for year in range(start_year, end_year + 1):
                    table_name = f"daily_quotes_{year}"
                    if table_name in yearly_tables:
                        tables_to_query.append(table_name)

            # 如果没有找到年表，检查是否存在默认表
            if not tables_to_query:
                cursor.execute("""
                    SELECT name FROM sqlite_master
                    WHERE type='table' AND name='daily_quotes'
                """)
                if cursor.fetchone():
                    tables_to_query = ['daily_quotes']

            if not tables_to_query:
                logger.warning("未找到任何行情数据表")
                return pd.DataFrame()

            # 构建 UNION ALL 查询，并使用窗口函数获取最新的记录（rn=1）和最早的记录（rn=period）
            union_parts = []
            for table in tables_to_query:
                union_parts.append(f"""
                    SELECT code, trade_date, close_price
                    FROM {table}
                    WHERE trade_date <= ?
                """)
            
            full_query = f"""
                SELECT code, trade_date, close_price,
                       ROW_NUMBER() OVER (PARTITION BY code ORDER BY trade_date DESC) as rn
                FROM ({' UNION ALL '.join(union_parts)})
            """
            
            query = f"""
                WITH ranked AS (
                    {full_query}
                )
                SELECT code, close_price, rn
                FROM ranked
                WHERE rn = 1 OR rn = ?
            """
            params = [end_date] * len(tables_to_query) + [period]
            
            # 一次性读取所需数据
            df_prices = pd.read_sql_query(query, conn, params=params)
            
            if df_prices.empty:
                logger.warning("没有足够数据计算RPS")
                return pd.DataFrame()

            # 使用 pivot 转换数据格式：行是 code，列是 rn (1 和 period)
            # 注意：使用 groupby 处理可能存在的重复或缺失数据
            pivot_df = df_prices.pivot(index='code', columns='rn', values='close_price')
            
            # 过滤出同时拥有 start_price (rn=period) 和 end_price (rn=1) 的股票
            if 1 not in pivot_df.columns or period not in pivot_df.columns:
                logger.warning("数据不足，无法计算涨跌幅")
                return pd.DataFrame()
                
            valid_df = pivot_df.dropna(subset=[1, period]).copy()
            if valid_df.empty:
                logger.warning("没有股票满足周期天数要求")
                return pd.DataFrame()

            # 过滤掉 start_price <= 0 的异常数据
            valid_df = valid_df[valid_df[period] > 0]
            
            # 计算涨跌幅
            valid_df['change_pct'] = (valid_df[1] - valid_df[period]) / valid_df[period] * 100
            valid_df['change_pct'] = valid_df['change_pct'].round(2)
            
            # 整理结果为需要的格式
            results_df = valid_df[['change_pct']].reset_index()
            results_df.columns.name = None  # 移除由于 pivot 带来的列名
            results_df['period'] = period
            results_df['end_date'] = end_date
            
            if results_df.empty:
                logger.warning("没有足够数据计算RPS")
                return pd.DataFrame()
            
            logger.info(f"成功计算 {len(results_df)} 只股票的涨跌幅")
            
            # 按涨跌幅从高到低排序
            df = results_df.sort_values('change_pct', ascending=False).reset_index(drop=True)
            
            # 计算RPS值
            total_stocks = len(df)
            df['rank'] = df.index + 1
            df['rps'] = 100 * (total_stocks - df['rank'] + 1) / total_stocks
            df['rps'] = df['rps'].round(2)
            
            logger.success(f"RPS计算完成，共 {total_stocks} 只股票")
            
            return df

        except Exception as e:
            logger.error(f"计算所有股票RPS失败: {e}")
            return pd.DataFrame()
        finally:
            conn.close()
    
    def get_top_stocks_by_rps(self, period: int, top_n: int = 50,
                              min_rps: float = 80.0,
                              end_date: Optional[str] = None) -> pd.DataFrame:
        """
        获取RPS排名前N的股票
        
        Args:
            period: RPS统计周期
            top_n: 返回前N只股票
            min_rps: 最低RPS值要求
            end_date: 截止日期
            
        Returns:
            RPS排名前N的股票DataFrame
        """
        df = self.calculate_all_stocks_rps(period, end_date)
        
        if df.empty:
            return df
        
        # 筛选RPS >= min_rps的股票
        df = df[df['rps'] >= min_rps]
        
        # 取前N只
        result = df.head(top_n).copy()
        
        # 添加股票名称
        result = self._add_stock_names(result)
        
        return result
    
    def _add_stock_names(self, df: pd.DataFrame) -> pd.DataFrame:
        """为结果添加股票名称"""
        if df.empty:
            return df
        
        conn = sqlite3.connect(self.db_path)
        try:
            query = "SELECT code, name FROM stock_info"
            stock_info = pd.read_sql_query(query, conn)
            df = df.merge(stock_info, on='code', how='left')
        finally:
            conn.close()
        
        return df
    
    def calculate_multiple_periods(self, periods: List[int] = [120, 250],
                                   end_date: Optional[str] = None) -> Dict[int, pd.DataFrame]:
        """
        计算多个周期的RPS值
        
        Args:
            periods: 周期列表，如[120, 250]
            end_date: 截止日期
            
        Returns:
            字典：{周期: DataFrame}
        """
        results = {}
        for period in periods:
            logger.info(f"计算 {period}日 RPS...")
            df = self.calculate_all_stocks_rps(period, end_date)
            results[period] = df
        
        return results
    
    def save_rps_to_db(self, df: pd.DataFrame, period: int, 
                      end_date: Optional[str] = None) -> bool:
        """
        将RPS计算结果保存到数据库
        
        Args:
            df: RPS计算结果DataFrame
            period: 统计周期
            end_date: 截止日期
            
        Returns:
            是否保存成功
        """
        if df.empty:
            logger.warning("RPS结果为空，跳过保存")
            return False
        
        conn = sqlite3.connect(self.db_path)
        try:
            # 创建RPS表（如果不存在）
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS rps_values (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT,
                    period INTEGER,
                    end_date TEXT,
                    change_pct REAL,
                    rank INTEGER,
                    rps REAL,
                    created_at TEXT,
                    UNIQUE(code, period, end_date)
                )
            """)
            
            # 准备数据
            now = datetime.now().isoformat()
            if end_date is None:
                end_date = datetime.now().strftime("%Y-%m-%d")
            
            # 保存数据
            for _, row in df.iterrows():
                cursor.execute("""
                    INSERT OR REPLACE INTO rps_values
                    (code, period, end_date, change_pct, rank, rps, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    row['code'],
                    period,
                    end_date,
                    row['change_pct'],
                    row['rank'],
                    row['rps'],
                    now
                ))
            
            conn.commit()
            logger.success(f"已保存 {len(df)} 条RPS数据到数据库")
            return True
            
        except Exception as e:
            logger.error(f"保存RPS数据到数据库失败: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()
    
    def get_historical_rps(self, code: str, period: int,
                          days: int = 30) -> pd.DataFrame:
        """
        获取某只股票的历史RPS趋势

        Args:
            code: 股票代码
            period: RPS周期
            days: 查询天数

        Returns:
            历史RPS数据DataFrame
        """
        conn = sqlite3.connect(self.db_path)

        try:
            query = """
                SELECT end_date, rps, change_pct, rank, created_at
                FROM rps_values
                WHERE code = ? AND period = ?
                ORDER BY end_date DESC
                LIMIT ?
            """
            df = pd.read_sql_query(query, conn, params=(code, period, days))
            return df

        except Exception as e:
            logger.error(f"获取股票 {code} 历史RPS失败: {e}")
            return pd.DataFrame()
        finally:
            conn.close()

    def calculate_historical_rps(self, periods: List[int] = [60, 120, 250],
                                  start_date: Optional[str] = None,
                                  end_date: Optional[str] = None,
                                  save_to_db: bool = True) -> Dict[int, pd.DataFrame]:
        """
        批量计算历史RPS数据(所有交易日)

        Args:
            periods: RPS周期列表，如[60, 120, 250]
            start_date: 开始日期，默认为最早交易日
            end_date: 结束日期，默认为最新交易日
            save_to_db: 是否保存到数据库

        Returns:
            字典：{周期: DataFrame}
        """
        logger.info("=" * 60)
        logger.info("开始批量计算历史RPS数据")
        logger.info("=" * 60)

        # 获取所有交易日期
        conn = sqlite3.connect(self.db_path)
        try:
            # 检查是否存在按年分表
            cursor = conn.cursor()
            cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table' AND name LIKE 'daily_quotes_%'
                ORDER BY name
            """)
            yearly_tables = [row[0] for row in cursor.fetchall()]

            if start_date is None or end_date is None:
                if yearly_tables:
                    # 使用按年分表查询日期范围
                    union_parts = []
                    for table in yearly_tables:
                        union_parts.append(f"SELECT MIN(trade_date) AS min_date, MAX(trade_date) AS max_date FROM {table}")
                    query = f"{' UNION ALL '.join(union_parts)}"
                    df = pd.read_sql_query(query, conn)
                    min_date = df['min_date'].min()
                    max_date = df['max_date'].max()
                else:
                    # 使用默认表
                    cursor.execute("""
                        SELECT MIN(trade_date), MAX(trade_date)
                        FROM daily_quotes
                    """)
                    min_date, max_date = cursor.fetchone()

                if start_date is None:
                    start_date = min_date
                if end_date is None:
                    end_date = max_date

            # 获取所有交易日
            if yearly_tables:
                # 筛选需要的年表
                start_year = int(start_date[:4])
                end_year = int(end_date[:4])
                relevant_tables = [t for t in yearly_tables
                                   if start_year <= int(t.split('_')[-1]) <= end_year]

                if relevant_tables:
                    union_parts = []
                    for table in relevant_tables:
                        union_parts.append(f"SELECT DISTINCT trade_date FROM {table} WHERE trade_date >= ? AND trade_date <= ?")
                    query = f"{' UNION ALL '.join(union_parts)}"
                    params = [start_date, end_date] * len(relevant_tables)
                    df = pd.read_sql_query(query, conn, params=params)
                    trade_dates = sorted(df['trade_date'].unique().tolist())
                else:
                    trade_dates = []
            else:
                # 使用默认表
                query = """
                    SELECT DISTINCT trade_date
                    FROM daily_quotes
                    WHERE trade_date >= ? AND trade_date <= ?
                    ORDER BY trade_date
                """
                trade_dates = pd.read_sql_query(query, conn, params=(start_date, end_date))['trade_date'].tolist()

            logger.info(f"日期范围: {start_date} ~ {end_date}")
            logger.info(f"交易日数量: {len(trade_dates)}")
            logger.info(f"RPS周期: {periods}")

        finally:
            conn.close()

        # 对每个周期计算所有交易日的RPS
        results = {}
        for period in periods:
            logger.info(f"\n开始计算 {period}日 RPS...")

            period_results = []
            for i, end_date in enumerate(trade_dates):
                logger.info(f"[{i+1}/{len(trade_dates)}] 计算日期 {end_date}")

                try:
                    df = self.calculate_all_stocks_rps(period, end_date)
                    if not df.empty:
                        period_results.append({
                            'end_date': end_date,
                            'df': df,
                            'count': len(df)
                        })
                except Exception as e:
                    logger.error(f"计算 {end_date} 的RPS失败: {e}")

            logger.success(f"{period}日 RPS计算完成，共 {len(period_results)} 个交易日")

            # 合并所有交易日的数据
            all_dfs = [item['df'] for item in period_results]
            if all_dfs:
                combined_df = pd.concat(all_dfs, ignore_index=True)
                results[period] = combined_df

                # 保存到数据库
                if save_to_db:
                    self.save_historical_rps_to_db(combined_df, period)

        logger.success("=" * 60)
        logger.success("历史RPS计算完成!")
        logger.success("=" * 60)

        return results

    def save_historical_rps_to_db(self, df: pd.DataFrame, period: int) -> bool:
        """
        批量保存历史RPS数据到数据库

        Args:
            df: RPS计算结果DataFrame
            period: 统计周期

        Returns:
            是否保存成功
        """
        if df.empty:
            logger.warning("RPS结果为空，跳过保存")
            return False

        conn = sqlite3.connect(self.db_path)
        try:
            # 创建RPS表（如果不存在）
            cursor = conn.cursor()
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS rps_values (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT,
                    period INTEGER,
                    end_date TEXT,
                    change_pct REAL,
                    rank INTEGER,
                    rps REAL,
                    created_at TEXT,
                    UNIQUE(code, period, end_date)
                )
            """)

            # 创建索引以加速查询
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_rps_period_date
                ON rps_values(period, end_date)
            """)
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_rps_code_period
                ON rps_values(code, period)
            """)

            # 准备数据
            now = datetime.now().isoformat()

            # 批量保存数据
            count = 0
            for _, row in df.iterrows():
                end_date = row.get('end_date')
                if end_date is None:
                    end_date = datetime.now().strftime("%Y-%m-%d")

                cursor.execute("""
                    INSERT OR REPLACE INTO rps_values
                    (code, period, end_date, change_pct, rank, rps, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    row['code'],
                    period,
                    end_date,
                    row['change_pct'],
                    row['rank'],
                    row['rps'],
                    now
                ))
                count += 1

            conn.commit()
            logger.success(f"已保存 {count} 条 {period}日 RPS数据到数据库")
            return True

        except Exception as e:
            logger.error(f"保存历史RPS数据到数据库失败: {e}")
            conn.rollback()
            return False
        finally:
            conn.close()


def main():
    """主函数：计算并展示RPS结果"""
    calculator = RPSCalculator()
    
    # 计算120日和250日RPS
    periods = [120, 250]
    
    for period in periods:
        print(f"\n{'='*60}")
        print(f"{period}日 RPS 排名前20")
        print(f"{'='*60}")
        
        # 获取排名前20且RPS>=80的股票
        top_stocks = calculator.get_top_stocks_by_rps(
            period=period,
            top_n=20,
            min_rps=80.0
        )
        
        if not top_stocks.empty:
            # 保存到数据库
            all_rps = calculator.calculate_all_stocks_rps(period)
            calculator.save_rps_to_db(all_rps, period)
            
            # 显示结果
            display_cols = ['rank', 'code', 'name', 'rps', 'change_pct']
            display_df = top_stocks[display_cols]
            
            # 重命名列
            display_df = display_df.rename(columns={
                'rank': '排名',
                'code': '代码',
                'name': '名称',
                'rps': 'RPS',
                'change_pct': '涨跌幅(%)'
            })
            
            print(display_df.to_string(index=False))
            print(f"\nRPS >= 80 的股票数量: {len(top_stocks)}")
        else:
            print("没有找到符合条件的股票")


if __name__ == "__main__":
    main()
