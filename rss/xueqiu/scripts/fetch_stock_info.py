#!/usr/bin/env python3
"""抓取雪球股票信息（公告/新闻/研报）"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(stock_id: str, info_type: str = "announcement", count: int = 10, fmt: str = "markdown"):
    with XueqiuFetcher() as f:
        feed = f.stock_info(stock_id, info_type=info_type, count=count)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="雪球股票信息")
    parser.add_argument("stock_id", help="股票代码（如 SZ000002）")
    parser.add_argument("-t", "--type", default="announcement",
                        choices=["announcement", "news", "research", "all"],
                        help="信息类型")
    parser.add_argument("-n", "--count", type=int, default=10)
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(stock_id=args.stock_id, info_type=args.type, count=args.count, fmt=args.format)
