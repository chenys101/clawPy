# 雪球数据抓取模块技术文档

## 概述

`clawPy/rss/xueqiu/` 是雪球(xueqiu.com)数据抓取与监控的 Python 实现，借鉴 RSSHub 的 xueqiu 路由。
使用 Playwright + playwright-stealth 绕过阿里云 WAF，所有 API 请求通过浏览器内 fetch 执行。

## 架构

```
CLI 层 (scripts/)           9 个 fetch_* 脚本 + watch_users.py
  │
监控层 (user_watcher.py)     UserWatcher — 用户资料解析/帖子拉取/定时监控/JSON 持久化
  │
核心抓取层 (fetcher.py)      XueqiuFetcher — Playwright 浏览器引擎，11 个路由方法
  │
解析层 (parser.py)           5 个 HTML 解析函数 (BeautifulSoup + 正则)
  │
模型层 (models.py)           FeedItem / Feed dataclass
  │
格式化层 (formatter.py)      RSS XML / JSON / Markdown 输出
  │
配置层 (config.py)           URL / Cookie / UA / 类型映射
```

## 安装依赖

```bash
pip install -r clawPy/rss/xueqiu/requirements.txt
playwright install chromium
```

依赖: `httpx`, `beautifulsoup4`, `lxml`, `loguru`, `playwright`, `playwright-stealth`

## 配置

编辑 `config.py` 或设置环境变量 `XUEQIU_COOKIES`。Cookie 用于需要登录的路由 (timeline, user_stock)。

## 数据模型

### FeedItem

```python
FeedItem(title, link, pub_date=None, description="", author="", guid="")
```

| 字段 | 类型 | 说明 |
|------|------|------|
| title | str | 标题 |
| link | str | 链接 |
| pub_date | datetime\|None | 发布日期 (CST) |
| description | str | 描述/正文 (含 HTML) |
| author | str | 作者 |
| guid | str | 全局唯一标识 |

方法: `to_dict()`, `to_markdown()`

### Feed

```python
Feed(title, link, description="", image=None, items=[])
```

方法: `to_dict()`, `to_markdown()`

## XueqiuFetcher API

```python
from clawPy.rss.xueqiu import XueqiuFetcher

with XueqiuFetcher(cookie="", timeout=30) as f:
    feed = f.hots(count=20)  # 返回 Feed 对象
```

### 请求策略 (三级降级)

| 方法 | 策略 | 场景 |
|------|------|------|
| `_browser_fetch(path)` | 浏览器内 JS fetch + WAF textarea 解包 | 主力 API |
| `_browser_fetch_via_page(page_url, api_pattern)` | 页面导航 + XHR 响应拦截 | fetch 被 WAF 拦截时降级 |
| `client` (httpx) | 普通 HTTP | 仅用于 danjuanapp (无 WAF) |

### 路由方法 (全部返回 Feed)

| 方法 | 参数 | 说明 | 需Cookie |
|------|------|------|:--------:|
| `today(limit=20)` | limit | 今日话题 (复用 hots API) | - |
| `hots(count=10, scope="day", page=1)` | count, scope, page | 热帖 (scope: day/week/month) | - |
| `user(user_id, post_type=10)` | user_id, post_type | 用户动态 (type: 0原发布/2长文/4问答/9热门/11交易) | - |
| `timeline(usergroup_id=-1, limit=15)` | group, limit | 关注时间线 | **Y** |
| `stock_info(stock_id, info_type="announcement", count=10)` | stock_id, type, count | 股票信息 (type: announcement/news/research/all) | - |
| `stock_comments(stock_id, count=20)` | stock_id, count | 股票评论 | - |
| `column(user_id, page=1)` | user_id, page | 用户专栏 | - |
| `favorite(user_id)` | user_id | 用户收藏 | - |
| `fund(fund_code)` | fund_code | 蛋卷基金净值 | - |
| `snb(portfolio_id)` | portfolio_id | 组合调仓信息 | - |
| `user_stock(user_id)` | user_id | 用户自选动态 | **Y** |
| `search_user(keyword)` | keyword | 搜索用户，返回用户信息 dict | - |

### post_type 枚举

| 值 | 含义 |
|----|------|
| 10 | 全部 (默认) |
| 0 | 原发布 |
| 2 | 长文 |
| 4 | 问答 |
| 9 | 热门 |
| 11 | 交易 |

## UserWatcher API

```python
from clawPy.rss.xueqiu import UserWatcher

watcher = UserWatcher(data_dir="clawPy/rss/xueqiu/data", max_posts=20)
```

### 数据文件

| 文件 | 格式 | 说明 |
|------|------|------|
| `user.json` | `{昵称: {user_id, screen_name, description, followers_count, ...}}` | 用户中心 |
| `watch_user.json` | `["昵称1", "昵称2"]` | 监听列表 |
| `posts_{user_id}.json` | `{user_id, nickname, updated_at, posts: [{id, title, text, raw_html, link, created_at}]}` | 帖子缓存 |

### 方法

**监听列表管理:**
- `load_watch_list()` → `list[str]`
- `save_watch_list(nicknames)`

**用户中心管理:**
- `load_user_center()` → `dict[str, dict]`
- `save_user_center(user_center)`
- `get_user_info(nickname)` → `dict | None`
- `resolve_user(nickname, fetcher)` → `dict | None` (自动搜索入库)
- `resolve_all(fetcher)` → `list[dict]`

**帖子拉取:**
- `fetch_user_posts(fetcher, user_id, nickname)` → `list[dict]`
- `fetch_all(fetcher=None)` — 拉取所有监听用户
- `watch(interval_seconds=300, fetcher=None)` — 定时循环拉取

**数据查询:**
- `get_user_data(user_id)` → `dict | None`
- `get_all_user_data()` → `list[dict]`
- `get_new_posts_since(user_id, since_iso)` → `list[dict]`

## Formatter API

```python
from clawPy.rss.xueqiu.formatter import feed_to_rss, feed_to_json, feed_to_markdown

feed_to_rss(feed)         # → RSS 2.0 XML 字符串
feed_to_json(feed, indent=2)  # → JSON 字符串
feed_to_markdown(feed)    # → Markdown 字符串
```

## Parser API

```python
from clawPy.rss.xueqiu.parser import (
    extract_stock_name,        # HTML → 股票名称
    extract_snb_cube_info,     # HTML → 组合信息 dict
    extract_snowman_target,    # HTML → 专栏信息 dict
    extract_article_detail,    # HTML → 正文文本
    strip_html_tags,           # 移除所有 HTML 标签
)
```

## CLI 脚本用法

所有脚本从**项目根目录**运行，`watch_users.py` 使用 `sys.path.insert` 导入。

### fetch_* 脚本 (统一模式)

```bash
# 今日话题
python3 clawPy/rss/xueqiu/scripts/fetch_today.py [-n LIMIT] [-f FORMAT]

# 热帖
python3 clawPy/rss/xueqiu/scripts/fetch_hots.py [-n COUNT] [-s day|week|month] [-f FORMAT]

# 用户动态
python3 clawPy/rss/xueqiu/scripts/fetch_user.py USER_ID [-t TYPE] [-f FORMAT]

# 关注时间线 (需要 Cookie)
python3 clawPy/rss/xueqiu/scripts/fetch_timeline.py [-n LIMIT] [-g GROUP] [-c COOKIE] [-f FORMAT]

# 股票信息
python3 clawPy/rss/xueqiu/scripts/fetch_stock_info.py STOCK_ID [-t TYPE] [-n COUNT] [-f FORMAT]

# 股票评论
python3 clawPy/rss/xueqiu/scripts/fetch_stock_comments.py STOCK_ID [-n COUNT] [-f FORMAT]

# 基金净值
python3 clawPy/rss/xueqiu/scripts/fetch_fund.py FUND_CODE [-f FORMAT]

# 组合调仓
python3 clawPy/rss/xueqiu/scripts/fetch_snb.py PORTFOLIO_ID [-f FORMAT]
```

`-f FORMAT`: `markdown` (默认) / `json`

### watch_users.py (监控管理)

```bash
python3 clawPy/rss/xueqiu/scripts/watch_users.py                # 一次性拉取
python3 clawPy/rss/xueqiu/scripts/watch_users.py --watch        # 定时监控
python3 clawPy/rss/xueqiu/scripts/watch_users.py --interval 60  # 间隔秒数
python3 clawPy/rss/xueqiu/scripts/watch_users.py --list         # 列出监听状态
python3 clawPy/rss/xueqiu/scripts/watch_users.py --show USER_ID # 查看帖子
python3 clawPy/rss/xueqiu/scripts/watch_users.py --add "昵称"   # 添加监听
python3 clawPy/rss/xueqiu/scripts/watch_users.py --remove "昵称" # 移除监听
python3 clawPy/rss/xueqiu/scripts/watch_users.py --users        # 查看用户中心
```

## 注意事项

- 首次使用会自动启动 Chromium 浏览器，需确保已执行 `playwright install chromium`
- WAF 可能间歇性触发验证码，stealth 插件可降低概率但仍不保证 100% 绕过
- Cookie 长期有效，过期后需更新 `config.py` 中的 `XUEQIU_COOKIES` 或环境变量
- `today` 路由的原 `listV2` API 已废弃 (405)，现复用 `hots` API
- `snb` 路由依赖页面 JS 渲染 `SNB.cubeInfo`，组合 ID 需确保有效
