#!/usr/bin/env python3
"""抓取雪球今日话题"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(limit: int = 10, fmt: str = "markdown"):
    with XueqiuFetcher() as f:
        feed = f.today(limit=limit)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="雪球今日话题")
    parser.add_argument("-n", "--limit", type=int, default=10, help="获取条数")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(limit=args.limit, fmt=args.format)
