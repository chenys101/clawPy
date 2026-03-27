# 脚本使用指南

## 📅 定时任务脚本

### 每日数据获取

**位置**: `scripts/daily_fetch/fetch_daily_quotes.py`

**功能**:
- 从数据库读取股票列表
- 拉取当日行情数据
- 按年份分表保存到 `daily_quotes_YYYY` 表

**使用**:
```bash
python py_workspace/scripts/daily_fetch/fetch_daily_quotes.py
```

**数据存储**:
- 行情数据按年份分表存储，如 `daily_quotes_2024`, `daily_quotes_2025`, `daily_quotes_2026`
- 自动创建和初始化当前年份和下一年的表
- 查询时会自动跨年表合并数据

**定时任务**（crontab）:
```bash
# 每天 18:00 执行
0 18 * * 1-6 cd /workspace && python py_workspace/scripts/daily_fetch/fetch_daily_quotes.py >> logs/daily.log 2>&1
```

## 📦 批量数据获取

### 获取历史数据

**位置**: `scripts/batch_fetch/`

**可用脚本**:
- `fetch_2024.py` - 拉取 2024 年数据
- `fetch_2025.py` - 拉取 2025 年数据
- `fetch_2026.py` - 拉取 2026 年数据

**功能**:
- 逐月拉取历史数据
- 支持断点续传
- 适用于首次数据初始化

**使用**:
```bash
python py_workspace/scripts/batch_fetch/fetch_2025.py
python py_workspace/scripts/batch_fetch/fetch_2026.py
```
**重新开始**: 删除进度文件后重新运行

## 📋 上市日期脚本

这些脚本用于获取和补充股票的上市日期信息。

**位置**: `scripts/list_dates/`

| 脚本 | 功能 |
|-----|------|
| fetch_list_dates_from_akshare.py | 从 akshare 批量获取上市日期 |
| supplement_list_dates.py | 补充缺失的上市日期 |
| supplement_kcb_list_dates.py | 补充科创板上市日期 |
| infer_kcb_list_dates.py | 推断早期科创板上市日期 |
| find_kcb_list_date.py | 查找科创板上市日期 |
| report_list_dates.py | 报告上市日期完成度 |

## 🛠️ 工具脚本

### RPS历史查询工具

**位置**: `tools/query_rps_history.py`

**功能**:
- 查询股票的历史RPS数据
- 支持按周期、日期范围查询
- 可视化展示RPS趋势

**使用**:
```bash
python py_workspace/tools/query_rps_history.py
```

### 监控工具

**位置**: `tools/monitor.py`

**功能**:
- 监控数据更新状态
- 检查数据完整性

**使用**:
```bash
python py_workspace/tools/monitor.py
```

## 📊 RPS计算脚本

### RPS计算工具

**位置**: `scripts/rps/calculate_historical_rps.py`

**功能**:
- 支持当天RPS计算（快速计算最新日期的RPS）
- 支持历史RPS批量计算（计算指定日期范围内所有交易日的RPS）
- 支持多个周期（60日、120日、250日等）
- 自动保存到数据库

**使用方法**:

```bash
# 计算当天RPS（默认模式）
python py_workspace/scripts/rps/calculate_historical_rps.py --mode daily

# 计算当天RPS，指定周期
python py_workspace/scripts/rps/calculate_historical_rps.py --mode daily --periods 60,120,250

# 计算历史RPS（过去一年，约250个交易日）
python py_workspace/scripts/rps/calculate_historical_rps.py --mode historical

# 指定日期范围计算历史RPS
python py_workspace/scripts/rps/calculate_historical_rps.py --mode historical --start-date 2025-01-01 --end-date 2025-12-31

# 查看帮助
python py_workspace/scripts/rps/calculate_historical_rps.py --help
```

**命令参数**:

| 参数 | 说明 | 示例 |
|------|------|------|
| `--mode` | 计算模式：daily(当天) 或 historical(历史批量) | `--mode daily` |
| `--periods` | RPS周期，逗号分隔 | `--periods 60,120,250` |
| `--start-date` | 开始日期，仅历史模式有效 | `--start-date 2025-01-01` |
| `--end-date` | 结束日期 | `--end-date 2025-12-31` |

**定时任务**（crontab）:
```bash
# 每个交易日 19:00 计算当天RPS
0 19 * * 1-6 cd /workspace && python py_workspace/scripts/rps/calculate_historical_rps.py --mode daily --periods 60,120,250 >> logs/rps.log 2>&1

```

**查询RPS数据**:

```python
# 查看某只股票的RPS趋势
from core.rps import RPSCalculator
calc = RPSCalculator()
print(calc.get_historical_rps("000001.SZ", 120, 30))

# 查询某日期的所有股票RPS
import sqlite3, pandas as pd
conn = sqlite3.connect('/workspace/stock_data.db')
df = pd.read_sql_query(
    "SELECT * FROM rps_values WHERE period=120 AND end_date='2026-03-23' ORDER BY rps DESC LIMIT 10",
    conn
)
print(df)

# 查询RPS>=90的股票
df = pd.read_sql_query(
    "SELECT * FROM rps_values WHERE period=120 AND rps>=90 ORDER BY rps DESC",
    conn
)
print(df)
```

## 📊 常见操作

### 查看数据库统计

```bash
sqlite3 /workspace/stock_data.db
```

```sql
-- 股票总数
SELECT COUNT(*) FROM stock_info;

-- 行情记录数
SELECT COUNT(*) FROM daily_quotes;

-- 日期范围
SELECT MIN(trade_date), MAX(trade_date) FROM daily_quotes;

-- 最新日期
SELECT MAX(trade_date) FROM daily_quotes;
```

## 🔧 故障排查

### 问题1: 数据库为空

**解决方案**:
1. 先运行批量数据获取脚本初始化数据（`scripts/batch_fetch/fetch_2024_2025_data.py`）
2. 再运行 `fetch_daily_quotes.py` 获取每日行情

### 问题2: 数据获取失败

**检查**:
1. 网络连接是否正常
2. API是否有限制
3. 查看日志文件：`/workspace/logs/`

### 问题3: 进度卡住

**解决方案**:
- 查看日志文件定位问题
- 重启脚本
- 检查MAX_WORKERS配置是否过高
