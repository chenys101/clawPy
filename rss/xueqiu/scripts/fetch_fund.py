#!/usr/bin/env python3
"""抓取蛋卷基金净值"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(fund_code: str, fmt: str = "markdown"):
    with XueqiuFetcher() as f:
        feed = f.fund(fund_code)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="蛋卷基金净值更新")
    parser.add_argument("fund_code", help="基金代码（如 040008）")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(fund_code=args.fund_code, fmt=args.format)
