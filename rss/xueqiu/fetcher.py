"""
雪球数据抓取器 — 借鉴 RSSHub lib/routes/xueqiu 的全部路由实现

使用 Playwright + playwright-stealth 绕过阿里云 WAF，
所有 API 请求通过浏览器内 fetch 执行，确保不被 WAF 拦截。
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone, timedelta
from typing import Optional
from urllib.parse import urlencode, quote

import httpx
from bs4 import BeautifulSoup
from loguru import logger
from playwright.sync_api import sync_playwright
from playwright_stealth import Stealth

from .config import (
    ROOT_URL,
    DANJUAN_URL,
    DEFAULT_UA,
    POST_TYPE_MAP,
    STOCK_INFO_TYPE_MAP,
    XUEQIU_COOKIES,
    DEFAULT_PAGE_SIZE,
)
from .models import Feed, FeedItem
from .parser import (
    extract_stock_name,
    extract_article_detail,
    extract_snb_cube_info,
    extract_snowman_target,
    strip_html_tags,
)

# 东八区时区偏移
CST = timezone(timedelta(hours=8))

# 浏览器内 fetch 并解析 JSON 的 JS 模板
_FETCH_JS = """async (url) => {
    try {
        const resp = await fetch(url);
        const text = await resp.text();
        // 处理阿里云 WAF 的 textarea 包裹
        const match = text.match(/<textarea[^>]*>([\\s\\S]+)<\\/textarea>/);
        const jsonStr = match ? match[1] : text;
        try {
            const data = JSON.parse(jsonStr);
            return { ok: true, status: resp.status, data };
        } catch(e) {
            return { ok: false, status: resp.status, body: text.substring(0, 500) };
        }
    } catch(e) {
        return { ok: false, status: -1, error: e.message };
    }
}"""


class XueqiuFetcher:
    """雪球数据抓取器 — 基于 Playwright 浏览器引擎"""

    def __init__(
        self,
        cookie: str = "",
        timeout: int = 30,
    ):
        self.cookie = cookie or XUEQIU_COOKIES
        self.timeout = timeout
        self._client = None  # 用于非 WAF 的外部请求 (danjuanapp)
        self._playwright = None
        self._browser = None
        self._ctx = None
        self._page = None
        self._token: Optional[str] = None
        self._stealth = Stealth()

    # ----------------------------------------------------------------
    # 内部基础设施
    # ----------------------------------------------------------------

    @property
    def client(self) -> httpx.Client:
        """httpx Client — 仅用于外部站点 (如 danjuanapp)"""
        if self._client is None:
            self._client = httpx.Client(
                headers={"User-Agent": DEFAULT_UA},
                timeout=self.timeout,
                follow_redirects=True,
            )
        return self._client

    def _ensure_page(self):
        """确保 Playwright 浏览器和页面已初始化"""
        if self._page is not None:
            return
        if self._playwright is None:
            self._playwright = sync_playwright().start()
        if self._browser is None:
            self._browser = self._playwright.chromium.launch(
                headless=True,
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                ],
            )
        self._ctx = self._browser.new_context(
            user_agent=DEFAULT_UA,
            viewport={"width": 1920, "height": 1080},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        self._page = self._ctx.new_page()
        self._stealth.use_sync(self._page)

        # 访问首页获取 cookie
        logger.info("正在启动浏览器并访问雪球首页...")
        self._page.goto(ROOT_URL, wait_until="domcontentloaded", timeout=30000)
        self._page.wait_for_function(
            "() => document.readyState === 'complete'", timeout=15000
        )
        self._page.wait_for_timeout(3000)

        # 验证是否被验证码拦截
        title = self._page.title()
        if "verif" in title.lower():
            logger.warning("雪球首页出现验证码，尝试继续...")

        # 注入用户 cookie (如果有)
        if self.cookie:
            cookie_items = []
            for item in self.cookie.split(";"):
                item = item.strip()
                if "=" in item:
                    k, v = item.split("=", 1)
                    cookie_items.append({
                        "name": k.strip(),
                        "value": v.strip(),
                        "domain": ".xueqiu.com",
                        "path": "/",
                    })
            if cookie_items:
                self._ctx.add_cookies(cookie_items)
                logger.info(f"已注入 {len(cookie_items)} 个用户 cookie")

        cookies = self._ctx.cookies()
        self._token = "; ".join(f'{c["name"]}={c["value"]}' for c in cookies)
        has_token = any(c["name"] == "xq_a_token" for c in cookies)
        logger.info(f"浏览器就绪，共 {len(cookies)} 个 cookie, xq_a_token={has_token}")

    def _browser_fetch(self, path: str) -> dict:
        """
        通过浏览器内 fetch 请求雪球 API（绕过 WAF）。
        path: 相对路径如 /statuses/hots.json?a=1&count=10
        """
        self._ensure_page()
        result = self._page.evaluate(_FETCH_JS, path)
        if not result.get("ok"):
            logger.debug(f"浏览器 fetch 失败: {path}, status={result.get('status')}")
        return result

    def _browser_fetch_via_page(self, page_url: str, api_pattern: str) -> dict | list:
        """
        通过导航到页面来触发 XHR，拦截 API 响应。
        用于浏览器内 fetch 被 WAF 拦截的情况。

        Args:
            page_url: 要导航的页面 URL
            api_pattern: 要拦截的 API URL 关键词
        """
        self._ensure_page()
        api_data = None

        def handle_response(response):
            nonlocal api_data
            if api_pattern in response.url and response.status == 200:
                try:
                    api_data = response.json()
                    return
                except Exception:
                    pass
                # 尝试从 WAF textarea 包裹中提取
                try:
                    text = response.text()
                    match = re.search(r'<textarea[^>]*>([\s\S]+)</textarea>', text)
                    if match:
                        api_data = json.loads(match.group(1))
                except Exception:
                    pass

        self._page.on("response", handle_response)
        try:
            self._page.goto(page_url, wait_until="domcontentloaded", timeout=30000)
            self._page.wait_for_load_state("networkidle", timeout=20000)
            self._page.wait_for_timeout(2000)
        finally:
            self._page.remove_listener("response", handle_response)

        if api_data is None:
            raise RuntimeError(
                f"页面导航未能拦截到 API 响应。"
                f"page_url={page_url}, api_pattern={api_pattern}"
            )

        # 导航回首页
        self._page.goto(ROOT_URL, wait_until="domcontentloaded", timeout=20000)
        self._page.wait_for_timeout(1000)
        return api_data

    def _browser_fetch_json(self, path: str) -> dict | list:
        """
        智能选择方式请求 API：
        1. 先尝试浏览器内 fetch
        2. 如果被 WAF 拦截 (返回 HTML)，抛出错误让调用方用 _browser_fetch_via_page
        """
        result = self._browser_fetch(path)
        if not result.get("ok"):
            raise RuntimeError(
                f"API 请求失败: {path}, "
                f"status={result.get('status')}, body={str(result.get('body', ''))[:200]}"
            )
        return result["data"]

    def _build_headers(self, cookie: str = "", referer: str = ROOT_URL) -> dict:
        """构造 httpx 请求头（用于外部站点）"""
        headers = {
            "User-Agent": DEFAULT_UA,
            "Referer": referer,
            "Accept": "application/json, text/plain, */*",
        }
        if cookie:
            headers["Cookie"] = cookie
        return headers

    def _parse_date(self, date_str: str | int | None) -> Optional[datetime]:
        """解析日期字符串或毫秒时间戳为 datetime（东八区）"""
        if date_str is None:
            return None
        # 毫秒时间戳
        if isinstance(date_str, (int, float)):
            if date_str > 1e12:  # 毫秒
                date_str = date_str / 1000
            return datetime.fromtimestamp(date_str, tz=CST)
        if isinstance(date_str, str) and date_str.strip():
            # 尝试多种格式
            formats = [
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d",
            ]
            for fmt in formats:
                try:
                    dt = datetime.strptime(str(date_str), fmt)
                    return dt.replace(tzinfo=CST)
                except (ValueError, TypeError):
                    continue
        return None

    # ================================================================
    # 路由实现
    # ================================================================

    def today(self, limit: int = DEFAULT_PAGE_SIZE) -> Feed:
        """
        今日话题 — 对应 today.ts
        注意: 原 listV2 API 已返回 405，改用 hots API 替代。
        """
        data = self._browser_fetch_json(
            f"/statuses/hots.json?a=1&count={limit}&page=1&scope=day&type=status&meigu=0"
        )
        items = []
        for item in data:
            description = item.get("text", "")
            title = item.get("title") or strip_html_tags(description)
            items.append(
                FeedItem(
                    title=title,
                    link=f"{ROOT_URL}{item.get('target', '')}",
                    pub_date=self._parse_date(item.get("created_at")),
                    description=description,
                    author=item.get("user", {}).get("screen_name", ""),
                )
            )

        return Feed(
            title="今日话题 - 雪球",
            link=f"{ROOT_URL}/today",
            description="雪球今日热门话题",
            items=items,
        )

    def hots(
        self,
        count: int = 10,
        scope: str = "day",
        page: int = 1,
    ) -> Feed:
        """热帖 — 对应 hots.ts"""
        data = self._browser_fetch_json(
            f"/statuses/hots.json?a=1&count={count}&page={page}&scope={scope}&type=status&meigu=0"
        )

        items = []
        for item in data:
            description = item.get("text", "")
            title = item.get("title") or strip_html_tags(description)
            items.append(
                FeedItem(
                    title=title,
                    link=f"{ROOT_URL}{item.get('target', '')}",
                    pub_date=self._parse_date(item.get("created_at")),
                    description=description,
                    author=item.get("user", {}).get("screen_name", ""),
                )
            )

        return Feed(
            title="热帖 - 雪球",
            link=ROOT_URL,
            description="雪球热门帖子",
            items=items,
        )

    def user(self, user_id: str, post_type: int = 10) -> Feed:
        """用户动态 — 对应 user.ts"""
        data = self._browser_fetch_json(
            f"/v4/statuses/user_timeline.json?user_id={user_id}&type={post_type}"
        )

        statuses = data.get("statuses", [])
        statuses = [s for s in statuses if s.get("mark") != 1]

        if not statuses:
            logger.warning(f"用户 {user_id} 没有有效的动态数据")

        items = []
        for item in statuses:
            retweeted = item.get("retweeted_status")
            retweeted_text = ""
            if retweeted:
                retweeted_text = (
                    f"\n\n> {retweeted.get('user', {}).get('screen_name', '')}: "
                    f"{retweeted.get('description', '')}\n\n"
                )
            description = (item.get("text") or item.get("description", "")) + retweeted_text
            title = item.get("title") or strip_html_tags(description)

            items.append(
                FeedItem(
                    title=title,
                    link=f"{ROOT_URL}{item.get('target', '')}",
                    pub_date=self._parse_date(item.get("created_at")),
                    description=description,
                )
            )

        user_info = statuses[0].get("user", {}) if statuses else {}
        screen_name = user_info.get("screen_name", user_id)
        typename = POST_TYPE_MAP.get(post_type, "全部")

        return Feed(
            title=f"{screen_name} 的雪球{typename}动态",
            link=f"{ROOT_URL}/u/{user_id}",
            description=f"{screen_name} 的雪球{typename}动态",
            items=items,
        )

    def timeline(
        self,
        usergroup_id: int = -1,
        limit: int = 15,
        cookie: str = "",
    ) -> Feed:
        """用户关注时间线 — 对应 timeline.ts (需要登录 Cookie)"""
        if not (cookie or self.cookie):
            raise ValueError(
                "用户关注时间线需要登录后的 Cookie。"
                "请设置 XUEQIU_COOKIES 或传入 cookie 参数。"
            )

        items: list[FeedItem] = []
        max_id = -1

        while len(items) < limit:
            params = f"source=user&usergroup_id={usergroup_id}"
            if max_id > 0:
                params += f"&max_id={max_id}"
            data = self._browser_fetch_json(
                f"/v4/statuses/system/home_timeline.json?{params}"
            )

            timeline = data.get("home_timeline", [])
            if not timeline:
                break

            for item in timeline:
                retweeted = item.get("retweeted_status")
                retweeted_text = ""
                if retweeted:
                    retweeted_text = (
                        f"\n\n> {retweeted.get('user', {}).get('screen_name', '')}: "
                        f"{retweeted.get('description', '')}\n\n"
                    )
                description = (item.get("text") or item.get("description", "")) + retweeted_text
                title = (
                    item.get("title")
                    or f"{item.get('user', {}).get('screen_name', '')}"
                    + (" 转发" if retweeted else "")
                )
                items.append(
                    FeedItem(
                        title=title,
                        link=f"{ROOT_URL}{item.get('target', '')}",
                        pub_date=self._parse_date(item.get("created_at")),
                        description=description,
                    )
                )

            max_id = data.get("next_max_id", -1)
            if max_id == -1:
                break

        return Feed(
            title="雪球关注动态",
            link=ROOT_URL,
            description="雪球关注用户的最新动态",
            items=items[:limit],
        )

    def stock_info(
        self,
        stock_id: str,
        info_type: str = "announcement",
        count: int = 10,
    ) -> Feed:
        """股票信息 — 对应 stock-info.ts"""
        source = STOCK_INFO_TYPE_MAP.get(info_type, "announcement")
        link = f"{ROOT_URL}/S/{stock_id}"

        if source == "all":
            api_path = "/statuses/search.json"
        else:
            api_path = "/statuses/stock_timeline.json"

        params = urlencode({
            "symbol_id": stock_id,
            "symbol": stock_id,
            "source": source,
            "count": count,
            "page": 1,
            "sort": "alpha",
            "comment": 0,
            "hl": 0,
        })
        data = self._browser_fetch_json(f"{api_path}?{params}")

        # 获取股票名称 — 访问股票页面
        stock_name = ""
        try:
            self._ensure_page()
            self._page.goto(link, wait_until="domcontentloaded", timeout=20000)
            self._page.wait_for_timeout(2000)
            html = self._page.content()
            stock_name = extract_stock_name(html)
            # 导航回首页
            self._page.goto(ROOT_URL, wait_until="domcontentloaded", timeout=20000)
            self._page.wait_for_timeout(1000)
        except Exception as e:
            logger.debug(f"获取股票名称失败: {e}")

        items = []
        for item in data.get("list", []):
            title = item.get("title") or strip_html_tags(item.get("description", ""))
            items.append(
                FeedItem(
                    title=title,
                    description=item.get("description", ""),
                    pub_date=self._parse_date(item.get("created_at")),
                    link=f"{ROOT_URL}{item.get('target', '')}",
                )
            )

        return Feed(
            title=f"{stock_id} {stock_name} - {source}",
            link=link,
            description=f"{stock_name} - {source}",
            items=items,
        )

    def stock_comments(self, stock_id: str, count: int = 20) -> Feed:
        """股票评论 — 对应 stock-comments.tsx"""
        link = f"{ROOT_URL}/S/{stock_id}"

        # 通过导航股票页面拦截评论 API
        data = self._browser_fetch_via_page(
            link, "/symbol/search/status"
        )

        # 获取股票名称
        stock_name = ""
        try:
            self._ensure_page()
            stock_name = extract_stock_name(self._page.content())
        except Exception:
            pass

        items = []
        for item in data.get("list", []):
            item_link = f"{ROOT_URL}{item.get('target', '')}"
            quote_cards = item.get("quote_cards")
            if quote_cards:
                item_link = quote_cards[0].get("target_url", item_link)

            user_name = item.get("user", {}).get("screen_name", "")
            text = item.get("text", "")
            retweeted = item.get("retweeted_status")
            source = item.get("source", "")

            description = f"{user_name}:\n\n{'-' * 40}\n\n{text or ''}"
            if retweeted:
                description += f"\n\n{'-' * 40}\n\n{retweeted.get('text', '')}\n\n{'-' * 40}\n"
            else:
                description += f"\n\n{'-' * 40}\n"
            description += f"----来源于: {source}"

            title = item.get("title") or strip_html_tags(text)

            items.append(
                FeedItem(
                    title=title,
                    description=description,
                    pub_date=self._parse_date(item.get("created_at")),
                    link=item_link,
                )
            )

        return Feed(
            title=f"{stock_id} {stock_name} - 评论",
            link=link,
            description=f"{stock_name} - 评论",
            items=items,
        )

    def column(self, user_id: str, page: int = 1) -> Feed:
        """用户专栏 — 对应 column.ts"""
        # 通过导航到专栏页面拦截 API
        page_url = f"{ROOT_URL}/{user_id}/column"
        data = self._browser_fetch_via_page(
            page_url, "/statuses/original/timeline.json"
        )

        # 获取用户名 — 从页面标题或重新请求
        screen_name = user_id
        try:
            self._ensure_page()
            title = self._page.title()
            if title and "雪球" in title:
                screen_name = title.replace(" - 雪球", "").strip()
        except Exception:
            pass

        items = []
        for item in data.get("list", []):
            items.append(
                FeedItem(
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    pub_date=self._parse_date(item.get("created_at")),
                    link=f"{ROOT_URL}{item.get('target', '')}",
                    author=screen_name,
                )
            )

        return Feed(
            title=f"{screen_name} - 雪球",
            link=page_url,
            description="",
            items=items,
        )

    def favorite(self, user_id: str) -> Feed:
        """用户收藏动态 — 对应 favorite.ts"""
        data = self._browser_fetch_json(f"/favorites.json?userid={user_id}")

        # 获取用户名
        screen_name = user_id
        try:
            user_data = self._browser_fetch_json(
                f"/statuses/original/show.json?user_id={user_id}"
            )
            screen_name = user_data.get("user", {}).get("screen_name", user_id)
        except Exception:
            pass

        items = []
        for item in data.get("list", []):
            items.append(
                FeedItem(
                    title=item.get("title", ""),
                    description=item.get("description", ""),
                    pub_date=self._parse_date(item.get("created_at")),
                    link=f"{ROOT_URL}{item.get('target', '')}",
                )
            )

        return Feed(
            title=f"{screen_name} 的雪球收藏动态",
            link=f"{ROOT_URL}/u/{user_id}",
            description=f"{screen_name} 的雪球收藏动态",
            items=items,
        )

    def fund(self, fund_code: str) -> Feed:
        """蛋卷基金净值更新 — 对应 fund.ts (使用 httpx，danjuanapp 无 WAF)"""
        app_url = f"{DANJUAN_URL}/funding/{fund_code}"
        api_url = f"{DANJUAN_URL}/djapi/fund/{fund_code}"

        resp = self.client.get(
            api_url,
            headers={"User-Agent": DEFAULT_UA, "Referer": app_url},
        )
        data = resp.json()
        fund_data = data.get("data", {})
        derived = fund_data.get("fund_derived", {})

        fd_name = fund_data.get("fd_name", fund_code)
        fd_full_name = fund_data.get("fd_full_name", fd_name)
        fd_code = fund_data.get("fd_code", fund_code)
        unit_nav = derived.get("unit_nav", "N/A")
        nav_grtd = derived.get("nav_grtd", "0")
        end_date = derived.get("end_date", "")

        description = f"基金代码 {fd_code}\n今日净值({end_date}) ¥{unit_nav} "
        title = fd_full_name

        try:
            grtd_val = float(nav_grtd)
            if grtd_val > 0:
                description += f"\n日涨跌 {nav_grtd}%"
                title += f" +{nav_grtd}%"
            elif grtd_val < 0:
                description += f"\n日跌跌 {nav_grtd}%"
                title += f" {nav_grtd}%"
            else:
                description += "无波动"
                title += " 持平"
        except (ValueError, TypeError):
            pass

        return Feed(
            title=fd_name,
            link=app_url,
            description=description,
            items=[
                FeedItem(
                    title=title,
                    description=description,
                    pub_date=self._parse_date(end_date),
                    link=app_url,
                )
            ],
        )

    def snb(self, portfolio_id: str) -> Feed:
        """组合最新调仓信息 — 对应 snb.ts"""
        self._ensure_page()
        url = f"{ROOT_URL}/p/{portfolio_id}"
        self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
        self._page.wait_for_function(
            "() => document.readyState === 'complete'", timeout=15000
        )
        # 等待 SNB.cubeInfo 被 JS 渲染
        try:
            self._page.wait_for_function(
                "() => typeof SNB !== 'undefined' && SNB.cubeInfo",
                timeout=10000,
            )
        except Exception:
            logger.debug("等待 SNB.cubeInfo 超时，尝试直接提取")
        self._page.wait_for_timeout(2000)

        # 用 JS 提取 cubeInfo
        cube_info = self._page.evaluate("""() => {
            if (typeof SNB !== 'undefined' && SNB.cubeInfo) {
                return SNB.cubeInfo;
            }
            // fallback: 从 HTML 提取
            const match = document.documentElement.innerHTML.match(/SNB\\.cubeInfo\\s*=\\s*\\{(.+)\\}/);
            if (match) {
                try { return JSON.parse('{' + match[1] + '}'); } catch(e) {}
            }
            return { _page_title: document.title, _page_url: window.location.href };
        }""")

        if not cube_info or "_page_title" in cube_info:
            title = cube_info.get("_page_title", "") if cube_info else self._page.title()
            logger.error(f"SNB 页面标题: {title}, URL: {self._page.url}")
            # 导航回首页
            self._page.goto(ROOT_URL, wait_until="domcontentloaded", timeout=20000)
            self._page.wait_for_timeout(1000)
            raise ValueError(
                f"无法从页面提取组合信息: {portfolio_id} "
                f"(页面标题: {title}，该组合可能不存在或需要登录)"
            )

        name = cube_info.get("name", portfolio_id)
        description = cube_info.get("description", "")

        sell_rebalancing = cube_info.get("sell_rebalancing", {})
        histories = sell_rebalancing.get("rebalancing_histories", [])
        updated_at = sell_rebalancing.get("updated_at", "")

        detail_parts = []
        for h in histories:
            prev_weight = h.get("prev_weight_adjusted", 0) or 0
            detail_parts.append(
                f"{h.get('stock_name', '')} from {prev_weight} to {h.get('target_weight', 0)}"
            )
        detail = ",\n".join(detail_parts)

        # 导航回首页
        self._page.goto(ROOT_URL, wait_until="domcontentloaded", timeout=20000)
        self._page.wait_for_timeout(1000)

        return Feed(
            title=f"{name} 的调仓历史",
            link=url,
            description=description,
            items=[
                FeedItem(
                    title=f"{name} 的上一笔调仓",
                    description=detail,
                    pub_date=self._parse_date(updated_at),
                    link=url,
                    guid=f"xueqiu::snb::{portfolio_id}::{updated_at}",
                )
            ],
        )

    def user_stock(self, user_id: str, cookie: str = "") -> Feed:
        """用户自选动态 — 对应 user-stock.ts (需要登录 Cookie)"""
        if not (cookie or self.cookie):
            raise ValueError(
                "用户自选动态需要登录后的 Cookie。"
                "请设置 XUEQIU_COOKIES 或传入 cookie 参数。"
            )

        data = self._browser_fetch_json(
            f"/v5/stock/portfolio/stock/list.json?category=1&size=1000&uid={user_id}"
        )
        stocks = data.get("data", {}).get("stocks", [])

        screen_name = user_id
        try:
            user_data = self._browser_fetch_json(
                f"/statuses/original/show.json?user_id={user_id}"
            )
            screen_name = user_data.get("user", {}).get("screen_name", user_id)
        except Exception:
            pass

        items = []
        for item in stocks:
            created_dt = self._parse_date(item.get("created", ""))
            created_display = (
                created_dt.strftime("%Y-%m-%d %H:%M:%S") if created_dt else str(item.get("created", ""))
            )
            items.append(
                FeedItem(
                    title=f"@{screen_name} 关注了股票 {item.get('name', '')}",
                    description=(
                        f"@{screen_name} 在{created_display} 关注了 "
                        f"{item.get('marketplace', '')} "
                        f"{item.get('name', '')}({item.get('exchange', '')}:{item.get('symbol', '')})。"
                    ),
                    pub_date=created_dt,
                    link=f"{ROOT_URL}/s/{item.get('symbol', '')}",
                )
            )

        return Feed(
            title=f"{screen_name} 的雪球自选动态",
            link=f"{ROOT_URL}/u/{user_id}",
            description=f"@{screen_name} 的雪球自选动态",
            items=items,
        )

    def search_user(self, keyword: str) -> dict | None:
        """
        搜索用户 — 通过页面搜索框触发 API 请求并拦截结果。
        返回用户信息 dict（包含 id, screen_name 等），未找到返回 None。
        """
        self._ensure_page()

        # 确保在首页
        self._page.goto(ROOT_URL, wait_until="networkidle", timeout=30000)
        self._page.wait_for_timeout(2000)

        search_result = None

        def handle_response(response):
            nonlocal search_result
            url = response.url
            if "/search/user.json" in url and response.status == 200:
                try:
                    data = response.json()
                    users = data.get("list", [])
                    if users:
                        search_result = users[0]
                except Exception:
                    pass

        self._page.on("response", handle_response)
        try:
            search_input = (
                self._page.query_selector('input[placeholder*="搜索"]')
                or self._page.query_selector('input[type="search"]')
                or self._page.query_selector('.search-input input')
                or self._page.query_selector('#search-input')
            )
            if search_input:
                search_input.click()
                search_input.fill(keyword)
                self._page.wait_for_timeout(1000)
                search_input.press("Enter")
                self._page.wait_for_timeout(5000)
            else:
                self._page.evaluate(f"window.location.href = '/k?q={quote(keyword)}&type=0'")
                self._page.wait_for_timeout(5000)
        finally:
            self._page.remove_listener("response", handle_response)

        # 导航回首页
        self._page.goto(ROOT_URL, wait_until="domcontentloaded", timeout=20000)
        self._page.wait_for_timeout(1000)

        return search_result

    # ----------------------------------------------------------------
    # 资源管理
    # ----------------------------------------------------------------

    def close(self):
        """关闭所有资源"""
        if self._client:
            self._client.close()
            self._client = None
        if self._page:
            self._page.close()
            self._page = None
        if self._ctx:
            self._ctx.close()
            self._ctx = None
        if self._browser:
            self._browser.close()
            self._browser = None
        if self._playwright:
            self._playwright.stop()
            self._playwright = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
