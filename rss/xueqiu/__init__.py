"""
雪球 (xueqiu.com) RSS 数据抓取模块

借鉴 RSSHub lib/routes/xueqiu 的实现，提供 Python 版本。

功能路由:
  - today       : 今日话题
  - hots        : 热帖
  - user        : 用户动态
  - timeline    : 用户关注时间线 (需要 cookie)
  - stock_info  : 股票信息 (公告/新闻/研报)
  - stock_comments: 股票评论
  - column      : 用户专栏
  - favorite    : 用户收藏动态
  - fund        : 蛋卷基金净值更新
  - snb         : 组合最新调仓信息
  - user_stock  : 用户自选动态 (需要 cookie)
"""

from .fetcher import XueqiuFetcher
from .models import FeedItem, Feed
from .user_watcher import UserWatcher

__all__ = ["XueqiuFetcher", "FeedItem", "Feed", "UserWatcher"]
