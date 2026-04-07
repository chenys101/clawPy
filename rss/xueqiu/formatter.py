"""RSS Feed 格式化工具 — 将 Feed 转换为标准 RSS XML 或 Atom"""

from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from typing import Optional
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.sax.saxutils import escape

from .models import Feed, FeedItem

CST = timezone(timedelta(hours=8))


def feed_to_rss(feed: Feed) -> str:
    """将 Feed 对象转换为 RSS 2.0 XML 字符串"""
    rss = Element("rss", version="2.0", xmlns_atom="http://www.w3.org/2005/Atom")
    channel = SubElement(rss, "channel")

    _add_text(channel, "title", feed.title)
    _add_text(channel, "link", feed.link)
    _add_text(channel, "description", feed.description or feed.title)

    if feed.image:
        image = SubElement(channel, "image")
        _add_text(image, "url", feed.image)
        _add_text(image, "title", feed.title)
        _add_text(image, "link", feed.link)

    for item in feed.items:
        rss_item = SubElement(channel, "item")
        _add_text(rss_item, "title", item.title)
        _add_text(rss_item, "link", item.link)
        _add_text(rss_item, "description", item.description)
        if item.author:
            _add_text(rss_item, "author", item.author)
        if item.pub_date:
            _add_text(rss_item, "pubDate", _format_rfc822(item.pub_date))
        if item.guid:
            guid = SubElement(rss_item, "guid")
            guid.text = item.guid
            guid.set("isPermaLink", "false")

    return _prettify(rss)


def feed_to_json(feed: Feed, indent: int = 2) -> str:
    """将 Feed 对象转换为 JSON 字符串"""
    return json.dumps(feed.to_dict(), ensure_ascii=False, indent=indent)


def feed_to_markdown(feed: Feed) -> str:
    """将 Feed 对象转换为 Markdown 字符串"""
    return feed.to_markdown()


def _add_text(parent: Element, tag: str, text: str):
    el = SubElement(parent, tag)
    el.text = escape(text or "")


def _format_rfc822(dt: datetime) -> str:
    """格式化日期为 RFC 822 (RSS 要求)"""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=CST)
    return dt.strftime("%a, %d %b %Y %H:%M:%S %z")


def _prettify(element: Element) -> str:
    """美化 XML 输出"""
    from xml.dom.minidom import parseString
    rough = tostring(element, encoding="unicode")
    parsed = parseString(rough)
    return parsed.toprettyxml(indent="  ", encoding=None)
