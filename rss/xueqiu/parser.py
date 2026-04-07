"""HTML 解析工具 — 借鉴 RSSHub 的 cheerio 解析逻辑"""

from __future__ import annotations

import json
import re
from typing import Optional

from bs4 import BeautifulSoup


def extract_snb_cube_info(html: str) -> Optional[dict]:
    """
    从雪球组合页面 HTML 提取 SNB.cubeInfo JSON 数据。
    借鉴 RSSHub snb.ts 中的正则解析逻辑。
    """
    pattern = r"SNB\.cubeInfo\s*=\s*\{(.+)\}"
    match = re.search(pattern, html)
    if not match:
        return None
    try:
        return json.loads("{" + match.group(1) + "}")
    except json.JSONDecodeError:
        return None


def extract_snowman_target(html: str) -> Optional[dict]:
    """
    从雪球用户专栏页面提取 SNOWMAN_TARGET 变量。
    借鉴 RSSHub column.ts 中的 JSDOM 执行逻辑。
    """
    pattern = r"SNOWMAN_TARGET\s*=\s*(\{.+?\});"
    match = re.search(pattern, html, re.DOTALL)
    if not match:
        return None
    try:
        raw = match.group(1).replace("undefined", "null")
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def extract_stock_name(html: str) -> str:
    """
    从雪球股票页面提取股票名称。
    借鉴 RSSHub stock-info.ts 中的 cheerio 提取逻辑。
    """
    soup = BeautifulSoup(html, "html.parser")
    el = soup.select_one(".stock-name")
    if el:
        return el.get_text(strip=True).split("(")[0]
    return ""


def extract_article_detail(html: str) -> str:
    """
    从雪球帖子详情页提取文章正文。
    借鉴 RSSHub today.ts 中的 cheerio 提取逻辑。
    """
    soup = BeautifulSoup(html, "html.parser")
    el = soup.select_one(".article__bd__detail")
    if el:
        return el.decode_contents()
    # 备选: 尝试 article__bd
    el = soup.select_one(".article__bd")
    if el:
        return el.decode_contents()
    return ""


def strip_html_tags(text: str) -> str:
    """移除 HTML 标签，仅保留纯文本"""
    soup = BeautifulSoup(text, "html.parser")
    return soup.get_text(separator=" ", strip=True)
