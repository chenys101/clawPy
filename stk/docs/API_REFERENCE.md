# API 参考文档

## 核心模块

### StockDataFetcher（数据抓取器）

**位置**: `core/fetcher.py`

#### 初始化

```python
from core.fetcher import StockDataFetcher

fetcher = StockDataFetcher(db_path="/workspace/stock_data.db", preferred_source='tencent')
```

**参数**:
- `db_path`: 数据库路径（默认 `/workspace/stock_data.db`）
- `preferred_source`: 优先数据源（可选）
  - `None` - 默认，自动选择数据源
  - `'tencent'` - 腾讯财经
  - `'eastmoney'` - 东方财富
  - `'sina'` - 新浪财经
  - `'yahoo'` - Yahoo Finance
  - `'tdx'` - 通达信
  - `'baostock'` - BaoStock

#### 主要方法

##### fetch_stock_list()

获取股票列表

```python
stock_list = fetcher.fetch_stock_list()
```

**返回**: pandas DataFrame
- `code`: 股票代码
- `name`: 股票名称
- `market`: 市场
- `list_date`: 上市日期
- `industry`: 行业

##### filter_stocks(stock_list)

筛选符合条件的股票

```python
filtered = fetcher.filter_stocks(stock_list)
```

**过滤条件**:
- 排除 ST 股票
- 上市时间 > 1 年
- 只保留上交所/深交所

##### fetch_daily_quotes(stock_codes, start_date, end_date, use_thread=True)

获取行情数据

```python
quotes = fetcher.fetch_daily_quotes(
    stock_codes=['000001.SZ', '600000.SH'],
    start_date='2024-01-01',
    end_date='2024-12-31',
    use_thread=True
)
```

**参数**:
- `stock_codes`: 股票代码列表
- `start_date`: 开始日期（默认数据库最新日期+1）
- `end_date`: 结束日期（默认今天）
- `use_thread`: 是否使用多线程（默认True）

**返回**: dict `{code: DataFrame}`

##### save_stock_info(stock_info)

保存股票基本信息

```python
fetcher.save_stock_info(stock_list)
```

##### save_daily_quotes(quotes_data)

保存行情数据

```python
success_count = fetcher.save_daily_quotes(quotes_data)
```

**返回**: 成功保存的股票数量

##### get_latest_trade_date()

获取数据库最新交易日期

```python
latest_date = fetcher.get_latest_trade_date()
```

**返回**: 最新日期字符串（YYYY-MM-DD）

##### run_task()

执行完整的数据抓取任务

```python
fetcher.run_task()
```

**流程**:
1. 获取股票列表
2. 筛选股票
3. 保存基本信息
4. 拉取行情数据
5. 保存到数据库

---

### RPSCalculator（RPS计算器）

**位置**: `core/rps.py`

#### 初始化

```python
from core.rps import RPSCalculator

calculator = RPSCalculator(db_path="/workspace/stock_data.db")
```

#### 主要方法

##### calculate_all_stocks_rps(period)

计算所有股票的RPS值

```python
df = calculator.calculate_all_stocks_rps(period=120)
```

**参数**:
- `period`: RPS周期（天数），如 60, 120, 250

**返回**: pandas DataFrame
- `code`: 股票代码
- `period`: 周期
- `end_date`: 截止日期
- `change_pct`: 涨跌幅
- `rank`: 排名
- `rps`: RPS值

##### get_top_stocks_by_rps(period, top_n=10, min_rps=None)

获取RPS排名前N的股票

```python
top_stocks = calculator.get_top_stocks_by_rps(
    period=120,
    top_n=10,
    min_rps=80.0
)
```

**参数**:
- `period`: RPS周期
- `top_n`: 返回数量
- `min_rps`: 最低RPS值过滤

**返回**: pandas DataFrame

##### calculate_multiple_periods(periods)

计算多个周期的RPS

```python
df = calculator.calculate_multiple_periods([60, 120, 250])
```

**参数**:
- `periods`: 周期列表，如 [60, 120, 250]

**返回**: pandas DataFrame

##### get_stock_rps_history(code, period)

查询单只股票的历史RPS

```python
history = calculator.get_stock_rps_history(
    code='000001.SZ',
    period=120
)
```

**返回**: pandas DataFrame

---

## 工具函数

### is_listed_over_one_year(list_date_str)

判断股票是否上市超过1年

```python
from core.fetcher import StockDataFetcher

fetcher = StockDataFetcher()
result = fetcher.is_listed_over_one_year('2020-01-01')
```

**返回**: bool

### is_not_st(name)

判断是否为非ST股票

```python
result = fetcher.is_not_st('平安银行')  # True
result = fetcher.is_not_st('ST平安')   # False
```

**返回**: bool

---

## 配置

### core/config.py

```python
# 数据库路径
DB_PATH = "/workspace/stock_data.db"

# 日志路径
LOG_PATH = "/workspace/logs"

# 最大并发线程数
MAX_WORKERS = 10
```

---

## 使用示例

### 完整流程：获取数据并计算RPS

```python
from core.fetcher import StockDataFetcher
from core.rps import RPSCalculator

# 1. 获取股票列表
fetcher = StockDataFetcher()
stock_list = fetcher.fetch_stock_list()
filtered_stocks = fetcher.filter_stocks(stock_list)

# 2. 获取行情数据
stock_codes = filtered_stocks['code'].tolist()
quotes = fetcher.fetch_daily_quotes(
    stock_codes,
    start_date='2024-01-01',
    end_date='2024-12-31'
)
fetcher.save_daily_quotes(quotes)

# 3. 计算RPS
calculator = RPSCalculator()
df = calculator.calculate_all_stocks_rps(period=120)

# 4. 获取TOP10
top10 = calculator.get_top_stocks_by_rps(period=120, top_n=10)
print(top10)
```

### 查询特定股票

```python
import sqlite3
import pandas as pd

conn = sqlite3.connect('/workspace/stock_data.db')

# 查询股票信息
stock_info = pd.read_sql(
    "SELECT * FROM stock_info WHERE code='000001.SZ'",
    conn
)

# 查询历史行情
history = pd.read_sql(
    "SELECT * FROM daily_quotes WHERE code='000001.SZ' ORDER BY trade_date DESC LIMIT 30",
    conn
)

# 查询RPS值
rps = pd.read_sql(
    "SELECT * FROM rps_values WHERE code='000001.SZ' AND period=120 ORDER BY end_date DESC LIMIT 10",
    conn
)

conn.close()
```
