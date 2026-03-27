# 数据库结构

数据库位置：`/workspace/stock_data.db`

## 表结构

### 1. stock_info（股票基本信息表）

| 字段 | 类型 | 说明 |
|-----|------|------|
| code | TEXT | 股票代码（主键），格式如 `000001.SZ` |
| name | TEXT | 股票名称 |
| list_date | TEXT | 上市日期，格式 `YYYY-MM-DD` |
| industry | TEXT | 所属行业 |
| market | TEXT | 市场：`sh`（上海）、`sz`（深圳）、`bj`（北京） |
| updated_at | TEXT | 更新时间，ISO格式 |

```sql
CREATE TABLE stock_info (
    code TEXT PRIMARY KEY,
    name TEXT,
    list_date TEXT,
    industry TEXT,
    market TEXT,
    updated_at TEXT
)
```

### 2. daily_quotes_{YEAR}（每日行情表，按年份分表）

**表名格式**：`daily_quotes_2026`、`daily_quotes_2027` 等，每年创建一个独立的表

| 字段 | 类型 | 说明 |
|-----|------|------|
| id | INTEGER | 主键（自增） |
| code | TEXT | 股票代码 |
| trade_date | TEXT | 交易日期，格式 `YYYY-MM-DD` |
| open_price | REAL | 开盘价 |
| high_price | REAL | 最高价 |
| low_price | REAL | 最低价 |
| close_price | REAL | 收盘价 |
| volume | INTEGER | 成交量（股） |
| amount | REAL | 成交额（元） |
| change_pct | REAL | 涨跌幅（%） |
| turnover_rate | REAL | 换手率（%） |
| pe_ratio | REAL | 市盈率 |
| pb_ratio | REAL | 市净率 |
| total_market_cap | REAL | 总市值（元） |
| circ_market_cap | REAL | 流通市值（元） |
| created_at | TEXT | 创建时间，ISO格式 |

**唯一索引**：`(code, trade_date)`

```sql
CREATE TABLE daily_quotes_{YEAR} (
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
```

**说明**：
- 数据按年份自动分表存储，提高查询性能
- 表名后缀为年份，如 `daily_quotes_2026`
- 系统会根据 `trade_date` 自动选择正确的表

### 3. rps_values（RPS计算结果表）

| 字段 | 类型 | 说明 |
|-----|------|------|
| id | INTEGER | 主键（自增） |
| code | TEXT | 股票代码 |
| period | INTEGER | RPS周期（天数），如 60、120、250 |
| end_date | TEXT | 截止日期，格式 `YYYY-MM-DD` |
| change_pct | REAL | 涨跌幅（%） |
| rank | INTEGER | 排名 |
| rps | REAL | RPS值（0-100） |
| created_at | TEXT | 创建时间，ISO格式 |

```sql
CREATE TABLE rps_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT,
    period INTEGER,
    end_date TEXT,
    change_pct REAL,
    rank INTEGER,
    rps REAL,
    created_at TEXT
)
```

### 4. fetch_log（抓取日志表）

| 字段 | 类型 | 说明 |
|-----|------|------|
| id | INTEGER | 主键（自增） |
| fetch_date | TEXT | 抓取日期，格式 `YYYY-MM-DD` |
| stocks_count | INTEGER | 股票总数 |
| success_count | INTEGER | 成功数量 |
| failed_count | INTEGER | 失败数量 |
| error_msg | TEXT | 错误信息 |
| created_at | TEXT | 创建时间，ISO格式 |

```sql
CREATE TABLE fetch_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fetch_date TEXT,
    stocks_count INTEGER,
    success_count INTEGER,
    failed_count INTEGER,
    error_msg TEXT,
    created_at TEXT
)
```

## 常用查询示例

### 查询所有股票基本信息
```sql
SELECT * FROM stock_info ORDER BY code
```

### 查询某只股票历史行情（跨年份表）
```sql
-- 方法1：指定年份
SELECT * FROM daily_quotes_2026
WHERE code = '000001.SZ'
ORDER BY trade_date DESC;

-- 方法2：查询所有年份表（使用UNION）
SELECT * FROM daily_quotes_2025 WHERE code = '000001.SZ'
UNION ALL
SELECT * FROM daily_quotes_2026 WHERE code = '000001.SZ'
ORDER BY trade_date DESC;
```

### 查询最新交易日行情
```sql
-- 需要先确定最新交易日和对应的表
WITH latest_date AS (
    SELECT MAX(trade_date) as max_date
    FROM (
        SELECT MAX(trade_date) as trade_date FROM daily_quotes_2026
        UNION
        SELECT MAX(trade_date) as trade_date FROM daily_quotes_2025
    )
)
SELECT dq.*, si.name
FROM daily_quotes_2026 dq
JOIN stock_info si ON dq.code = si.code
WHERE dq.trade_date = (SELECT max_date FROM latest_date)
ORDER BY dq.volume DESC
LIMIT 20
```

### 统计数据量
```sql
-- 股票总数
SELECT COUNT(*) FROM stock_info;

-- 各年份表统计
SELECT
    'daily_quotes_2026' as table_name,
    COUNT(*) as records,
    COUNT(DISTINCT code) as stocks,
    MIN(trade_date) as min_date,
    MAX(trade_date) as max_date
FROM daily_quotes_2026
UNION ALL
SELECT 'daily_quotes_2025', COUNT(*), COUNT(DISTINCT code), MIN(trade_date), MAX(trade_date) FROM daily_quotes_2025;

-- 总记录数
SELECT SUM(records) FROM (
    SELECT COUNT(*) as records FROM daily_quotes_2026
    UNION ALL
    SELECT COUNT(*) FROM daily_quotes_2025
);
```
