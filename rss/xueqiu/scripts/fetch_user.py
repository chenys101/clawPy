#!/usr/bin/env python3
"""抓取雪球用户动态"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(user_id: str, post_type: int = 10, fmt: str = "markdown"):
    with XueqiuFetcher() as f:
        feed = f.user(user_id, post_type=post_type)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="雪球用户动态")
    parser.add_argument("user_id", help="用户 ID")
    parser.add_argument("-t", "--type", type=int, default=10,
                        choices=[10, 0, 2, 4, 9, 11],
                        help="动态类型: 10=全部 0=原发布 2=长文 4=问答 9=热门 11=交易")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(user_id=args.user_id, post_type=args.type, fmt=args.format)
