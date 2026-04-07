"""雪球数据模型"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class FeedItem:
    """RSS 条目"""

    title: str
    link: str
    pub_date: Optional[datetime] = None
    description: str = ""
    author: str = ""
    guid: str = ""

    def to_dict(self) -> dict:
        d = {
            "title": self.title,
            "link": self.link,
            "pubDate": self.pub_date.isoformat() if self.pub_date else "",
            "description": self.description,
            "author": self.author,
        }
        if self.guid:
            d["guid"] = self.guid
        return d

    def to_markdown(self) -> str:
        """转换为 Markdown 格式"""
        lines = [
            f"## {self.title}",
            f"- 链接: {self.link}",
            f"- 作者: {self.author}" if self.author else "",
            f"- 时间: {self.pub_date}" if self.pub_date else "",
            "",
            self.description,
            "",
            "---",
        ]
        return "\n".join(line for line in lines if line)


@dataclass
class Feed:
    """RSS Feed"""

    title: str
    link: str
    description: str = ""
    image: Optional[str] = None
    items: list[FeedItem] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = {
            "title": self.title,
            "link": self.link,
            "description": self.description,
            "items": [item.to_dict() for item in self.items],
        }
        if self.image:
            d["image"] = self.image
        return d

    def to_markdown(self) -> str:
        """转换为 Markdown 格式"""
        lines = [
            f"# {self.title}",
            f"> {self.description}",
            f"> 来源: {self.link}",
            "",
        ]
        for item in self.items:
            lines.append(item.to_markdown())
        return "\n".join(lines)
