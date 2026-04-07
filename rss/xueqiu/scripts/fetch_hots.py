#!/usr/bin/env python3
"""抓取雪球热帖"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(count: int = 10, scope: str = "day", fmt: str = "markdown"):
    with XueqiuFetcher() as f:
        feed = f.hots(count=count, scope=scope)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="雪球热帖")
    parser.add_argument("-n", "--count", type=int, default=10, help="每页条数")
    parser.add_argument("-s", "--scope", choices=["day", "week", "month"], default="day")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(count=args.count, scope=args.scope, fmt=args.format)
