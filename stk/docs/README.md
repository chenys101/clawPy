# Stock Data Pipeline

股票数据抓取、处理和分析系统。

## 📁 目录结构

```
py_workspace/
├── core/                    # 核心模块
│   ├── config.py           # 配置文件
│   ├── fetcher.py          # 数据抓取器
│   └── rps.py              # RPS计算器
├── scripts/                 # 脚本目录
│   ├── daily_fetch/        # 每日数据获取
│   │   └── fetch_daily_quotes.py
│   ├── weekly_fetch/       # 每周数据获取
│   │   └── fetch_stock_list_weekly.py
│   ├── list_dates/         # 上市日期相关（已完成）
│   ├── batch_fetch/        # 批量历史数据获取
│   └── ...                 # 其他脚本
├── tools/                   # 工具脚本
├── test/                    # 一次性测试脚本
└── docs/                    # 文档
```

## 🚀 快速开始

### 1. 每日数据获取（定时任务）

```bash
# 获取当日行情
python py_workspace/scripts/daily_fetch/fetch_daily_quotes.py
```

### 2. 每周股票列表更新

```bash
# 每周执行一次
python py_workspace/scripts/weekly_fetch/fetch_stock_list_weekly.py
```

### 3. 批量获取历史数据

```bash
# 获取指定日期范围的历史数据
python py_workspace/scripts/batch_fetch/fetch_2024_2025_data.py
```

## 📊 功能模块

### 数据抓取（core/fetcher.py）

- **获取股票列表**: 从 akshare 获取 A 股列表
- **过滤股票**: 排除 ST 股票、上市<1年的股票
- **拉取行情**: 多线程获取历史/实时行情
- **保存数据**: 写入 SQLite 数据库

### RPS计算（core/rps.py）

- **计算RPS**: 支持多周期（60/120/250日）
- **排名分析**: 按涨跌幅计算相对强度
- **趋势查询**: 查询历史RPS变化

## 🗄️ 数据库

数据库文件：`/workspace/stock_data.db`

**详细表结构**：见 [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md)

**主要表**：
- `stock_info` - 股票基本信息
- `daily_quotes` - 每日行情
- `rps_values` - RPS计算结果
- `fetch_log` - 抓取日志

## 🔧 配置

编辑 `core/config.py`：

```python
DB_PATH = "/workspace/stock_data.db"  # 数据库路径
LOG_PATH = "/workspace/logs"           # 日志路径
MAX_WORKERS = 10                      # 并发线程数
```

## 📝 使用示例

### 从数据库查询

```python
import sqlite3
import pandas as pd

conn = sqlite3.connect('/workspace/stock_data.db')

# 查询股票列表
stocks = pd.read_sql("SELECT * FROM stock_info", conn)

# 查询行情数据
quotes = pd.read_sql(
    "SELECT * FROM daily_quotes WHERE code='000001.SZ'",
    conn
)

# 查询RPS数据
rps = pd.read_sql(
    "SELECT * FROM rps_values WHERE period=120 ORDER BY rps DESC LIMIT 10",
    conn
)

conn.close()
```

### 使用核心模块

```python
from core.fetcher import StockDataFetcher
from core.rps import RPSCalculator

# 数据抓取
fetcher = StockDataFetcher()
fetcher.run_task()

# RPS计算
calculator = RPSCalculator()
df = calculator.calculate_all_stocks_rps(period=120)
```

## 📖 更多文档

- [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) - 数据库结构详解
- [API_REFERENCE.md](API_REFERENCE.md) - API参考文档
- [RPS_CALCULATOR_README.md](RPS_CALCULATOR_README.md) - RPS计算说明

## ⚠️ 注意事项

1. **API限制**: 避免频繁请求，建议非交易高峰期运行
2. **数据更新**: 建议每日收盘后（18:00后）更新
3. **数据库备份**: 定期备份 stock_data.db 文件

## 📦 依赖

```
finshare
akshare
pandas
loguru
```
