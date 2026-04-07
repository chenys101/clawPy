#!/usr/bin/env python3
"""抓取雪球组合调仓信息"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(portfolio_id: str, fmt: str = "markdown"):
    with XueqiuFetcher() as f:
        feed = f.snb(portfolio_id)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="雪球组合调仓信息")
    parser.add_argument("portfolio_id", help="组合代码（如 ZH1288184）")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(portfolio_id=args.portfolio_id, fmt=args.format)
