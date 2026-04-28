# Security and Bug Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 修复代码中硬编码Cookie的安全风险、清理Git仓库中的DB文件，并修复 RPS Pandas 计算的逻辑边界问题。

**Architecture:** 
1. 环境变量化 Cookie，移除硬编码。
2. 修改 `.gitignore` 并从 Git 历史中移除二进制数据库文件。
3. 优化 Pandas `pivot` 为 `pivot_table`，实现 `min_data_days` 逻辑，去除年份硬编码。

**Tech Stack:** Python, Pandas, Git, SQLite

---

### Task 1: 修复安全风险与 Git 仓库卫生

**Files:**
- Modify: `/workspace/rss/xueqiu/config.py`
- Modify: `/workspace/.gitignore`

- [ ] **Step 1: 移除硬编码 Cookie**

```python
# 修改 /workspace/rss/xueqiu/config.py
import os

# 雪球根 URL
ROOT_URL = "https://xueqiu.com"

# 蛋卷基金 URL
DANJUAN_URL = "https://danjuanapp.com"

# Cookie 配置 (用于需要登录的路由: timeline, user_stock)
XUEQIU_COOKIES = os.environ.get("XUEQIU_COOKIES", "")
```

- [ ] **Step 2: 更新 .gitignore 忽略数据库文件**

在 `/workspace/.gitignore` 末尾追加：
```text
# Databases
*.db
*.sqlite
*.sqlite3
```

- [ ] **Step 3: 从 Git 索引中移除现有的 DB 文件**

```bash
git rm --cached test_mock.db stock_data.db
```

- [ ] **Step 4: Commit**

```bash
git add rss/xueqiu/config.py .gitignore
git commit -m "fix: remove hardcoded cookie and ignore sqlite db files"
```

### Task 2: 修复 calculate_all_stocks_rps 逻辑缺陷

**Files:**
- Modify: `/workspace/stk/core/rps.py`

- [ ] **Step 1: 优化代码**

修改 `calculate_all_stocks_rps` 方法：
1. 移除 `start_year = max(end_year - estimated_years, 2024)` 中的 `2024` 硬编码限制。
2. 将 `pivot_df = df_prices.pivot(...)` 替换为 `pivot_table(..., aggfunc='first')`，增强对重复数据的容错。
3. 确保在计算前验证该股票的数据天数满足 `min_data_days` 限制。

- [ ] **Step 2: Commit**

```bash
git add stk/core/rps.py
git commit -m "fix: resolve min_data_days and pivot issues in RPS calculation"
```

### Task 3: 重构测试代码

**Files:**
- Rename/Modify: `/workspace/test_rps.py` -> `/workspace/stk/scripts/test/test_rps.py`

- [ ] **Step 1: 转换为标准的 unittest 或 pytest**
不应该在项目根目录放置一次性脚本。将 `test_rps.py` 移动到测试目录并重构为标准测试。

- [ ] **Step 2: Commit**

```bash
git rm test_rps.py
git add stk/scripts/test/test_rps.py
git commit -m "test: refactor test_rps.py into standard test"
```
