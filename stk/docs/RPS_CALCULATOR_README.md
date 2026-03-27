# RPS 计算器

## 简介

RPS（Relative Price Strength，相对价格强度）是陶博士选股体系中的核心指标，用于衡量股票相对市场的表现强度。

## 计算公式

```
RPS = 100 × (总股票数 - 排名 + 1) / 总股票数
```

其中：
- **排名**: 按指定周期的涨跌幅从高到低排序
- **总股票数**: 参与排名的股票总数

## RPS 值含义

| RPS 值 | 表现 | 说明 |
|-------|------|------|
| RPS >= 90 | 优异 | 前10% |
| RPS >= 80 | 良好 | 前20% |
| RPS >= 60 | 一般 | 前40% |
| RPS < 60 | 较差 | 后60% |

## 选股标准

- **重点关注**: RPS >= 80 的股票
- **优先考虑**: RPS >= 90 的股票
- **趋势确认**: RPS 曲线向上运行

## 使用方法

### 基本使用

```python
from core.rps import RPSCalculator

calculator = RPSCalculator()

# 计算 120 日 RPS
df = calculator.calculate_all_stocks_rps(period=120)

# 获取 TOP10
top10 = calculator.get_top_stocks_by_rps(period=120, top_n=10)
print(top10)
```

### 多周期计算

```python
# 同时计算 60、120、250 日 RPS
df = calculator.calculate_multiple_periods([60, 120, 250])
```

### 查询历史 RPS

```python
# 查询某只股票的 RPS 历史趋势
history = calculator.get_stock_rps_history(
    code='000001.SZ',
    period=120
)
print(history)
```

## 常用周期

| 周期 | 说明 |
|-----|------|
| 60 | 短期趋势（3个月） |
| 120 | 中期趋势（半年） |
| 250 | 长期趋势（1年） |

**陶博士建议**：重点关注 120 日和 250 日 RPS

## 示例脚本

查看 `examples/` 目录下的示例代码：

- `rps_usage.py` - 完整使用示例
- `rps_quick_test.py` - 快速测试脚本
