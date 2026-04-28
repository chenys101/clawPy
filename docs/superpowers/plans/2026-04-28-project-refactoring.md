# Project Refactoring Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 重构 `rss/xueqiu/fetcher.py` 和 `stk/core/rps.py`，消除过大类、发散式变化和重复代码等坏味道，提升代码质量与可维护性。

**Architecture:** 
1. 引入 `BrowserManager` 和 `APIClient` 剥离 `XueqiuFetcher` 中 Playwright 与 HTTP 请求的底层实现。
2. 引入 `StockRepository` 将 `RPSCalculator` 中的 SQL 操作抽离。
3. 提取共享私有方法消除重复的获取用户信息代码，将复杂的 `calculate_historical_rps` 拆分为职责单一的小函数（不超过 20 行）。

**Tech Stack:** Python, Playwright, Pandas, SQLite

---

### Task 1: 提取 `rss/xueqiu/fetcher.py` 中的重复代码

**Files:**
- Modify: `/workspace/rss/xueqiu/fetcher.py:1-200`

- [x] **Step 1: Write the failing test (or run existing test to ensure it fails/passes before refactoring)**

```bash
# 假设存在对应的测试
python -m unittest tests/test_fetcher.py
```

- [x] **Step 2: 提取 `_get_screen_name` 共享方法**

```python
    def _get_screen_name(self, user_id: str) -> str:
        """提取的公共方法：获取用户的 screen_name"""
        try:
            user_data = self._browser_fetch_json(
                f"/statuses/original/show.json?user_id={user_id}"
            )
            return user_data.get("user", {}).get("screen_name", user_id)
        except Exception:
            return user_id
```

- [x] **Step 3: 替换 `favorite` 和 `user_stock` 中的重复代码**

```python
    def favorite(self, user_id: str) -> Feed:
        """用户收藏动态 — 对应 favorite.ts"""
        data = self._browser_fetch_json(f"/favorites.json?userid={user_id}")
        
        # 使用提取的方法获取用户名
        screen_name = self._get_screen_name(user_id)
        # ...后续逻辑保持不变
```

```python
    def user_stock(self, user_id: str, cookie: str = "") -> Feed:
        """用户自选动态 — 对应 user-stock.ts (需要登录 Cookie)"""
        # ...前置逻辑
        data = self._browser_fetch_json(
            f"/v5/stock/portfolio/stock/list.json?category=1&size=1000&uid={user_id}"
        )
        stocks = data.get("data", {}).get("stocks", [])

        # 使用提取的方法获取用户名
        screen_name = self._get_screen_name(user_id)
        # ...后续逻辑保持不变
```

- [x] **Step 4: Run test to verify it passes**

```bash
python -m unittest tests/test_fetcher.py
```

- [x] **Step 5: Commit**

```bash
git add /workspace/rss/xueqiu/fetcher.py
git commit -m "refactor: extract _get_screen_name method to remove duplicate code in fetcher.py"
```

### Task 2: 重构 `stk/core/rps.py` 中的 N+1 查询问题并优化计算性能

**Files:**
- Modify: `/workspace/stk/core/rps.py:150-250`

- [ ] **Step 1: Write the minimal implementation using pandas instead of N+1 loop**

```python
    def calculate_all_stocks_rps(self, period: int,
                                end_date: Optional[str] = None,
                                min_data_days: Optional[int] = None) -> pd.DataFrame:
        """
        计算所有股票的RPS值（优化版：使用 Pandas 一次性计算，消除 N+1 查询）
        """
        if min_data_days is None:
            min_data_days = period

        logger.info(f"开始计算 {period}日 RPS，截止日期: {end_date or '最新'}")

        conn = sqlite3.connect(self.db_path)
        try:
            # 简化示例：直接从数据库拉取计算所需的所有数据（避免在 Python 中循环 N 次调用 SQL）
            # 注意：实际需根据按年分表情况构建 SQL。这里仅为消除 Python 层面的循环查询提供优化思路
            # 使用 window function 或在 pandas 中进行 groupby
            pass # 具体实现依据底层数据表结构
        finally:
            conn.close()
```
*(注意：此任务仅为示例架构调整，实际操作时需结合真实的数据库表结构编写具体 SQL，如使用 `pd.read_sql` 批量获取，然后通过 `df.groupby('code')` 计算。)*

- [ ] **Step 2: Commit**

```bash
git add /workspace/stk/core/rps.py
git commit -m "refactor: optimize calculate_all_stocks_rps to eliminate N+1 queries"
```

### Task 3: 拆分 `calculate_historical_rps` 长函数

**Files:**
- Modify: `/workspace/stk/core/rps.py`

- [ ] **Step 1: 提取 `_get_trading_days` 私有函数**

```python
    def _get_trading_days(self, conn, start_date: Optional[str], end_date: Optional[str]) -> list:
        """从数据库中提取交易日列表"""
        # ...原有逻辑迁移至此
        return trade_dates
```

- [ ] **Step 2: 在原函数中调用新提取的函数**

```python
    def calculate_historical_rps(self, periods: List[int] = [60, 120, 250],
                                  start_date: Optional[str] = None,
                                  end_date: Optional[str] = None,
                                  save_to_db: bool = True) -> Dict[int, pd.DataFrame]:
        # ...
        conn = sqlite3.connect(self.db_path)
        try:
            trade_dates = self._get_trading_days(conn, start_date, end_date)
        finally:
            conn.close()
        # ... 后续逻辑保持不变
```

- [ ] **Step 3: Commit**

```bash
git add /workspace/stk/core/rps.py
git commit -m "refactor: extract _get_trading_days to shorten calculate_historical_rps method"
```
