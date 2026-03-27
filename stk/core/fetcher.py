#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
股票盘后数据定时抓取脚本
每天 18:00 抓取符合条件的股票数据并保存到 SQLite 数据库

过滤条件：
1. 上市时间 > 1 年
2. 非 ST 股票
"""

import sqlite3
import pandas as pd
from datetime import datetime, timedelta
from loguru import logger
import finshare as fs
from pathlib import Path
import akshare as ak
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

from .config import DB_PATH, LOG_PATH, MAX_WORKERS

# 导入腾讯数据源
from finshare.sources import TencentDataSource


class StockDataFetcher:
    """股票数据抓取器"""

    def __init__(self, db_path: str = DB_PATH, preferred_source: str = None):
        self.db_path = db_path
        self.preferred_source = preferred_source  # 优先数据源: 'tencent', 'eastmoney', 'sina' 等

        # 如果指定了优先数据源，初始化对应的数据源实例
        self.data_source = None
        if self.preferred_source == 'tencent':
            self.data_source = TencentDataSource()
            logger.info(f"已设置优先数据源: 腾讯财经 (tencent)")

        self._init_db()
        
    def _get_year_table_name(self, trade_date: str) -> str:
        """根据交易日期获取年份表名"""
        try:
            year = datetime.strptime(trade_date, "%Y-%m-%d").year
            return f"daily_quotes_{year}"
        except:
            return "daily_quotes_2026"  # 默认使用2026表

    def _init_year_table(self, conn: sqlite3.Connection, year: int):
        """初始化指定年份的行情表"""
        table_name = f"daily_quotes_{year}"
        cursor = conn.cursor()

        cursor.execute(f"""
            CREATE TABLE IF NOT EXISTS {table_name} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT,
                trade_date TEXT,
                open_price REAL,
                high_price REAL,
                low_price REAL,
                close_price REAL,
                volume INTEGER,
                amount REAL,
                change_pct REAL,
                turnover_rate REAL,
                pe_ratio REAL,
                pb_ratio REAL,
                total_market_cap REAL,
                circ_market_cap REAL,
                created_at TEXT,
                UNIQUE(code, trade_date)
            )
        """)
        conn.commit()
        logger.info(f"初始化表: {table_name}")

    def _init_db(self):
        """初始化数据库表结构"""
        logger.info(f"初始化数据库: {self.db_path}")

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 创建股票基本信息表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stock_info (
                code TEXT PRIMARY KEY,
                name TEXT,
                list_date TEXT,
                industry TEXT,
                market TEXT,
                updated_at TEXT
            )
        """)

        # 创建抓取日志表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS fetch_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fetch_date TEXT,
                stocks_count INTEGER,
                success_count INTEGER,
                failed_count INTEGER,
                error_msg TEXT,
                created_at TEXT
            )
        """)

        # 初始化当前年份和下一年的行情表
        current_year = datetime.now().year
        self._init_year_table(conn, current_year)
        self._init_year_table(conn, current_year + 1)

        conn.close()
        logger.success("数据库初始化完成")
    
    def is_listed_over_one_year(self, list_date_str: str) -> bool:
        """判断股票是否上市超过1年"""
        # 如果没有上市日期数据，暂时返回 True（不进行时间过滤）
        # 后续可以通过股票代码推断（老股票通常已上市很久）
        if not list_date_str or pd.isna(list_date_str):
            # 默认假设已上市超过1年，避免过滤掉所有股票
            return True
        
        try:
            # 处理不同的日期格式
            if isinstance(list_date_str, str):
                if len(list_date_str) == 8:  # YYYYMMDD
                    list_date = datetime.strptime(list_date_str, "%Y%m%d")
                elif len(list_date_str) == 10:  # YYYY-MM-DD
                    list_date = datetime.strptime(list_date_str, "%Y-%m-%d")
                else:
                    # 无法解析，默认返回 True
                    return True
            else:
                return True
            
            one_year_ago = datetime.now() - timedelta(days=365)
            return list_date <= one_year_ago
            
        except Exception as e:
            logger.warning(f"解析上市日期失败: {list_date_str}, 错误: {e}")
            return True
    
    def is_not_st(self, name: str) -> bool:
        """判断是否为非ST股票"""
        if not name or pd.isna(name):
            return False
        name = str(name).upper()
        # 排除 ST, *ST, SST, S*ST, S ST 等
        return not any(x in name for x in ['ST', '退市'])
    
    def filter_stocks(self, stock_list: pd.DataFrame) -> pd.DataFrame:
        """过滤符合条件的股票"""
        logger.info("开始筛选股票...")
        
        # 筛选条件
        filtered = stock_list.copy()
        
        # 1. 排除ST股票
        before_st = len(filtered)
        filtered = filtered[filtered['name'].apply(self.is_not_st)]
        after_st = len(filtered)
        logger.info(f"ST股票过滤: {before_st} -> {after_st} (排除 {before_st - after_st} 只)")
        
        # 2. 筛选上市时间>1年的股票
        before_listed = len(filtered)
        if 'list_date' in filtered.columns:
            filtered = filtered[filtered['list_date'].apply(self.is_listed_over_one_year)]
        after_listed = len(filtered)
        logger.info(f"上市时间过滤: {before_listed} -> {after_listed} (排除 {before_listed - after_listed} 只)")
        
        # 3. 添加更多过滤条件（可选）
        # 只保留主板和创业板，过滤北交所
        if 'market' in filtered.columns:
            before_market = len(filtered)
            filtered = filtered[filtered['market'].isin(['sh', 'sz'])]
            after_market = len(filtered)
            if before_market != after_market:
                logger.info(f"市场过滤: {before_market} -> {after_market} (排除 {before_market - after_market} 只北交所)")
        
        logger.success(f"最终筛选结果: {len(filtered)} 只股票符合条件")
        return filtered
    
    def save_stock_info(self, stock_info: pd.DataFrame):
        """保存股票基本信息到数据库"""
        if stock_info.empty:
            return
        
        conn = sqlite3.connect(self.db_path)
        now = datetime.now().isoformat()
        
        # 准备数据
        records = []
        for _, row in stock_info.iterrows():
            records.append({
                'code': row.get('code', ''),
                'name': row.get('name', ''),
                'list_date': str(row.get('list_date', '')),
                'industry': row.get('industry', ''),
                'market': row.get('market', ''),
                'updated_at': now
            })
        
        # 批量插入/更新
        df_to_save = pd.DataFrame(records)
        df_to_save.to_sql('stock_info', conn, if_exists='replace', index=False)
        
        conn.commit()
        conn.close()
        logger.success(f"已保存 {len(records)} 条股票基本信息")
    
    def save_daily_quotes(self, quotes_data: dict, use_batch: bool = True):
        """
        保存每日行情数据到数据库（按年份分表存储）

        Args:
            quotes_data: 股票数据字典 {code: DataFrame}
            use_batch: 是否使用批量插入优化
        """
        if not quotes_data:
            return

        if use_batch:
            return self._save_daily_quotes_batch(quotes_data)
        else:
            return self._save_daily_quotes_sequential(quotes_data)

    def _save_daily_quotes_batch(self, quotes_data: dict):
        """批量保存每日行情数据（优化版）"""
        if not quotes_data:
            return 0

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        now = datetime.now().isoformat()

        # 按表分组数据
        table_data = {}  # {table_name: [(values...), ...]}

        for code, df in quotes_data.items():
            if df is None or df.empty:
                continue

            for _, row in df.iterrows():
                trade_date = str(row.get('trade_date', ''))
                table_name = self._get_year_table_name(trade_date)

                # 确保表存在
                year = int(trade_date.split('-')[0]) if trade_date else datetime.now().year
                self._init_year_table(conn, year)

                # 收集数据
                if table_name not in table_data:
                    table_data[table_name] = []

                table_data[table_name].append((
                    code,
                    trade_date,
                    float(row.get('open_price', 0)),
                    float(row.get('high_price', 0)),
                    float(row.get('low_price', 0)),
                    float(row.get('close_price', 0)),
                    int(row.get('volume', 0)),
                    float(row.get('amount', 0)),
                    float(row.get('change_pct', 0)),
                    float(row.get('turnover_rate', 0)) if pd.notna(row.get('turnover_rate')) else None,
                    float(row.get('pe_ratio', 0)) if pd.notna(row.get('pe_ratio')) else None,
                    float(row.get('pb_ratio', 0)) if pd.notna(row.get('pb_ratio')) else None,
                    float(row.get('total_market_cap', 0)) if pd.notna(row.get('total_market_cap')) else None,
                    float(row.get('circ_market_cap', 0)) if pd.notna(row.get('circ_market_cap')) else None,
                    now
                ))

        # 批量插入
        success_count = 0
        for table_name, values in table_data.items():
            try:
                cursor.executemany(f"""
                    INSERT OR REPLACE INTO {table_name}
                    (code, trade_date, open_price, high_price, low_price, close_price,
                     volume, amount, change_pct, turnover_rate, pe_ratio, pb_ratio,
                     total_market_cap, circ_market_cap, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, values)
                conn.commit()
                success_count += len(values)
                logger.success(f"批量保存 {len(values)} 条记录到 {table_name}")
            except Exception as e:
                logger.error(f"批量保存到 {table_name} 失败: {e}")
                conn.rollback()

        conn.close()
        logger.success(f"✓ 批量保存完成: 共 {success_count} 条记录")
        return success_count

    def _save_daily_quotes_sequential(self, quotes_data: dict):
        """逐条保存每日行情数据（兼容旧版本）"""
        conn = sqlite3.connect(self.db_path)
        now = datetime.now().isoformat()

        success_count = 0
        table_counts = {}  # 统计每个表的记录数

        for code, df in quotes_data.items():
            if df is None or df.empty:
                continue

            try:
                # 按年份分组数据
                year_groups = {}
                for _, row in df.iterrows():
                    trade_date = str(row.get('trade_date', ''))
                    table_name = self._get_year_table_name(trade_date)

                    # 确保表存在
                    year = int(trade_date.split('-')[0]) if trade_date else datetime.now().year
                    self._init_year_table(conn, year)

                    if table_name not in year_groups:
                        year_groups[table_name] = []
                    year_groups[table_name].append(row)

                # 按表插入数据
                for table_name, rows in year_groups.items():
                    cursor = conn.cursor()
                    for row in rows:
                        cursor.execute(f"""
                            INSERT OR REPLACE INTO {table_name}
                            (code, trade_date, open_price, high_price, low_price, close_price,
                             volume, amount, change_pct, turnover_rate, pe_ratio, pb_ratio,
                             total_market_cap, circ_market_cap, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """, (
                            code,
                            str(row.get('trade_date', '')),
                            float(row.get('open_price', 0)),
                            float(row.get('high_price', 0)),
                            float(row.get('low_price', 0)),
                            float(row.get('close_price', 0)),
                            int(row.get('volume', 0)),
                            float(row.get('amount', 0)),
                            float(row.get('change_pct', 0)),
                            float(row.get('turnover_rate', 0)) if pd.notna(row.get('turnover_rate')) else None,
                            float(row.get('pe_ratio', 0)) if pd.notna(row.get('pe_ratio')) else None,
                            float(row.get('pb_ratio', 0)) if pd.notna(row.get('pb_ratio')) else None,
                            float(row.get('total_market_cap', 0)) if pd.notna(row.get('total_market_cap')) else None,
                            float(row.get('circ_market_cap', 0)) if pd.notna(row.get('circ_market_cap')) else None,
                            now
                        ))

                    # 统计
                    table_counts[table_name] = table_counts.get(table_name, 0) + len(rows)

                conn.commit()
                success_count += 1

            except Exception as e:
                logger.error(f"保存股票 {code} 数据失败: {e}")
                conn.rollback()

        conn.close()

        # 输出详细统计
        logger.success(f"已保存 {success_count} 只股票的行情数据")
        if table_counts:
            logger.info("按表统计:")
            for table_name, count in sorted(table_counts.items()):
                logger.info(f"  {table_name}: {count} 条记录")

        return success_count
    
    def save_fetch_log(self, fetch_date: str, stocks_count: int,
                       success_count: int, failed_count: int, error_msg: str = ""):
        """保存抓取日志"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        now = datetime.now().isoformat()
        
        cursor.execute("""
            INSERT INTO fetch_log 
            (fetch_date, stocks_count, success_count, failed_count, error_msg, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (fetch_date, stocks_count, success_count, failed_count, error_msg, now))
        
        conn.commit()
        conn.close()
    
    def get_latest_trade_date(self) -> str:
        """获取数据库中最新的交易日期（跨所有年份表查询）"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            # 查询所有年份表，获取最新日期
            cursor.execute("""
                SELECT name FROM sqlite_master
                WHERE type='table' AND name LIKE 'daily_quotes_%'
                ORDER BY name DESC
            """)
            tables = cursor.fetchall()

            latest_date = None
            for table in tables:
                table_name = table[0]
                cursor.execute(f"""
                    SELECT MAX(trade_date) FROM {table_name}
                """)
                result = cursor.fetchone()[0]
                if result and (latest_date is None or result > latest_date):
                    latest_date = result

            if latest_date:
                # 转换为日期对象并加1天
                latest_dt = datetime.strptime(latest_date, "%Y-%m-%d")
                next_date = latest_dt + timedelta(days=1)
                next_date_str = next_date.strftime("%Y-%m-%d")

                # 如果超过今天，就用今天
                today = datetime.now().strftime("%Y-%m-%d")
                if next_date_str > today:
                    next_date_str = today

                logger.info(f"数据库最新日期: {latest_date}, 建议抓取从: {next_date_str}")
                return next_date_str
            else:
                # 数据库为空，默认从今年第一天开始
                current_year = datetime.now().year
                default_date = f"{current_year}-01-01"
                logger.info(f"数据库为空，默认从: {default_date}")
                return default_date

        finally:
            conn.close()
    
    def fetch_single_stock_data(self, code: str, start_date: str, end_date: str, lock: threading.Lock) -> tuple:
        """
        抓取单只股票的数据（线程安全）

        Returns:
            (code, DataFrame) 或 (code, None)
        """
        try:
            # 如果指定了优先数据源，直接使用
            if self.data_source:
                from datetime import date
                start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

                data_list = self.data_source.get_historical_data(
                    code=code,
                    start_date=start_dt,
                    end_date=end_dt,
                    adjustment=fs.models.AdjustmentType.NONE
                )
                df = self._convert_to_dataframe(data_list)
            else:
                # 使用默认的数据源管理器
                df = fs.get_historical_data(code, start=start_date, end=end_date)

            if df is not None and not df.empty:
                # 仅在调试模式下输出每只股票的详细日志
                # logger.debug(f"[{code}] 获取成功: {len(df)} 条")
                return (code, df)
            else:
                return (code, None)
        except Exception as e:
            # 降级日志级别，减少输出
            logger.debug(f"[{code}] 获取失败: {e}")
            return (code, None)

    def _convert_to_dataframe(self, data_list):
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
            # 计算涨跌幅
            df['change_pct'] = df['close_price'].pct_change() * 100

        return df
    
    def fetch_stock_list(self) -> pd.DataFrame:
        """获取股票列表"""
        logger.info("正在获取股票列表...")
        try:
            # 使用 akshare 获取股票列表（finshare 的 get_stock_list 有 bug）
            import akshare as ak
            
            # 获取A股股票代码和名称
            stock_list = ak.stock_info_a_code_name()
            logger.success(f"获取到 {len(stock_list)} 只股票")
            
            # 重命名列以匹配预期格式
            stock_list = stock_list.rename(columns={'code': 'code', 'name': 'name'})
            
            # 转换股票代码为 finshare 格式 (000001 -> 000001.SZ)
            stock_list['code'] = stock_list['code'].apply(self._convert_code_format)
            
            # 添加市场字段
            stock_list['market'] = stock_list['code'].apply(self._get_market_from_code)
            
            # 添加默认的上市日期（后续会通过其他API补充）
            stock_list['list_date'] = None
            stock_list['industry'] = None
            
            return stock_list
            
        except Exception as e:
            logger.error(f"获取股票列表失败: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return pd.DataFrame()
    
    def _convert_code_format(self, code: str) -> str:
        """转换股票代码为 finshare 格式 (000001 -> 000001.SZ)"""
        if code.startswith('6'):
            return f"{code}.SH"
        elif code.startswith('0') or code.startswith('3'):
            return f"{code}.SZ"
        elif code.startswith('8') or code.startswith('4'):
            return f"{code}.BJ"
        else:
            return code
    
    def _get_market_from_code(self, code: str) -> str:
        """根据股票代码判断市场（格式化后的代码）"""
        if '.SH' in code or code.startswith('6'):
            return 'sh'
        elif '.SZ' in code or code.startswith(('0', '3')):
            return 'sz'
        elif '.BJ' in code or code.startswith(('8', '4')):
            return 'bj'
        else:
            return 'unknown'
    
    def fetch_daily_quotes(self, stock_codes: list, start_date: str = None, end_date: str = None, use_thread: bool = True) -> dict:
        """
        批量获取股票行情数据

        Args:
            stock_codes: 股票代码列表
            start_date: 开始日期，默认使用数据库最新日期+1
            end_date: 结束日期，默认为今天
            use_thread: 是否使用多线程
        """
        logger.info(f"正在获取 {len(stock_codes)} 只股票的行情数据...")

        # 默认获取最近1天数据
        if not start_date:
            start_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

        # 添加结束日期
        if not end_date:
            end_date = datetime.now().strftime("%Y-%m-%d")
        
        logger.info(f"日期范围: {start_date} ~ {end_date}")
        
        quotes_data = {}
        failed_count = 0
        
        if use_thread and len(stock_codes) > 1:
            # 使用多线程
            quotes_data = self._fetch_quotes_threaded(stock_codes, start_date, end_date)
            failed_count = len(stock_codes) - len(quotes_data)
        else:
            # 单线程（用于调试或少量股票）
            for i, code in enumerate(stock_codes):
                try:
                    # 如果指定了优先数据源，直接使用
                    if self.data_source:
                        from datetime import date
                        start_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                        end_dt = datetime.strptime(end_date, "%Y-%m-%d").date()

                        data_list = self.data_source.get_historical_data(
                            code=code,
                            start_date=start_dt,
                            end_date=end_dt,
                            adjustment=fs.models.AdjustmentType.NONE
                        )
                        df = self._convert_to_dataframe(data_list)
                    else:
                        df = fs.get_historical_data(code, start=start_date, end=end_date)

                    if df is not None and not df.empty:
                        quotes_data[code] = df
                    else:
                        logger.warning(f"股票 {code} 无数据")
                        failed_count += 1
                    
                    # 显示进度
                    if (i + 1) % 50 == 0:
                        logger.info(f"进度: {i + 1}/{len(stock_codes)}")
                        
                except Exception as e:
                    logger.error(f"获取股票 {code} 数据失败: {e}")
                    failed_count += 1
        
        logger.success(f"成功获取 {len(quotes_data)} 只股票数据, 失败 {failed_count} 只")
        return quotes_data
    
    def _fetch_quotes_threaded(self, stock_codes: list, start_date: str, end_date: str) -> dict:
        """使用多线程抓取股票数据（带进度统计）"""
        import time
        from collections import defaultdict

        quotes_data = {}
        lock = threading.Lock()
        completed = 0
        success_count = 0
        failed_count = 0
        last_progress_time = time.time()
        last_completed = 0
        start_time = time.time()

        def update_progress():
            """更新进度统计"""
            nonlocal completed, success_count, failed_count, last_progress_time, last_completed
            current_time = time.time()
            elapsed_since_last = current_time - last_progress_time

            if elapsed_since_last >= 10:  # 每 10 秒输出一次进度
                completed_delta = completed - last_completed
                speed = completed_delta / elapsed_since_last if elapsed_since_last > 0 else 0
                elapsed_total = current_time - start_time
                avg_speed = completed / elapsed_total if elapsed_total > 0 else 0

                remaining = len(stock_codes) - completed
                eta_seconds = remaining / avg_speed if avg_speed > 0 else 0
                eta_minutes = eta_seconds / 60

                logger.info(
                    f"多线程进度: {completed}/{len(stock_codes)} "
                    f"({completed/len(stock_codes)*100:.1f}%) | "
                    f"成功: {success_count} | 失败: {failed_count} | "
                    f"速度: {speed:.1f} 股/秒 (平均: {avg_speed:.1f}) | "
                    f"预计剩余: {eta_minutes:.1f} 分钟"
                )

                last_progress_time = current_time
                last_completed = completed

        def process_result(future):
            """处理单个任务结果"""
            nonlocal completed, success_count, failed_count
            try:
                code, df = future.result()
                if df is not None and not df.empty:
                    with lock:
                        quotes_data[code] = df
                        success_count += 1
                else:
                    with lock:
                        failed_count += 1
            except Exception as e:
                with lock:
                    failed_count += 1
                    logger.debug(f"处理结果异常: {e}")
            finally:
                with lock:
                    completed += 1
                    if completed % 100 == 0:  # 每处理 100 个更新一次进度
                        update_progress()

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # 提交所有任务
            future_to_code = {
                executor.submit(self.fetch_single_stock_data, code, start_date, end_date, lock): code
                for code in stock_codes
            }

            # 收集结果
            for future in as_completed(future_to_code):
                process_result(future)

        # 最终进度报告
        logger.success(
            f"多线程拉取完成 | 成功: {success_count} | 失败: {failed_count} | "
            f"耗时: {time.time() - start_time:.1f} 秒"
        )

        return quotes_data
    
    def run_task(self):
        """执行定时任务"""
        logger.info("=" * 60)
        logger.info(f"开始执行定时任务: {datetime.now()}")
        logger.info("=" * 60)
        
        try:
            # 1. 获取股票列表
            stock_list = self.fetch_stock_list()
            if stock_list.empty:
                raise Exception("股票列表为空")
            
            # 2. 筛选符合条件的股票
            filtered_stocks = self.filter_stocks(stock_list)
            
            # 3. 保存股票基本信息
            self.save_stock_info(filtered_stocks)
            
            # 4. 获取数据库最新日期
            latest_date = self.get_latest_trade_date()
            today = datetime.now().strftime("%Y-%m-%d")
            
            # 5. 选择抓取日期
            logger.info("\n" + "=" * 60)
            logger.info("日期选择")
            logger.info("=" * 60)
            logger.info(f"数据库最新日期: {latest_date}")
            logger.info(f"今天: {today}")
            logger.info(f"建议抓取起始日期: {latest_date}")
            logger.info("=" * 60)
            
            # 使用最新日期作为起始日期
            start_date = latest_date
            
            # 6. 获取行情数据
            stock_codes = filtered_stocks['code'].tolist()
            quotes_data = self.fetch_daily_quotes(stock_codes, start_date=start_date, use_thread=True)
            
            # 7. 保存行情数据
            success_count = self.save_daily_quotes(quotes_data)
            
            # 8. 记录日志
            fetch_date = datetime.now().strftime("%Y-%m-%d")
            failed_count = len(stock_codes) - success_count
            self.save_fetch_log(fetch_date, len(stock_codes), success_count, failed_count)
            
            logger.success("=" * 60)
            logger.info(f"任务执行完成! 成功: {success_count}, 失败: {failed_count}")
            logger.success("=" * 60)
            
        except Exception as e:
            logger.error(f"任务执行失败: {e}")
            fetch_date = datetime.now().strftime("%Y-%m-%d")
            self.save_fetch_log(fetch_date, 0, 0, 0, str(e))
            raise


def main():
    """主函数 - 直接执行一次数据抓取任务"""
    # 配置日志
    log_path = Path(LOG_PATH)
    log_path.mkdir(parents=True, exist_ok=True)

    logger.add(
        log_path / "stock_fetch_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="30 days",
        encoding="utf-8"
    )
    logger.add(
        log_path / "stock_fetch_latest.log",
        rotation="10 MB",
        encoding="utf-8"
    )

    # 创建数据抓取器并执行任务
    # 可以通过 preferred_source 参数指定优先数据源
    # 可选值: 'tencent' (腾讯), 'eastmoney' (东方财富), 'sina' (新浪), 'yahoo', 'tdx', 'baostock'
    fetcher = StockDataFetcher(DB_PATH, preferred_source='tencent')
    fetcher.run_task()


if __name__ == "__main__":
    main()
