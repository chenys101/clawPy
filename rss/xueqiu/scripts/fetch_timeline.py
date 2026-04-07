#!/usr/bin/env python3
"""抓取雪球用户关注时间线（需要 Cookie）"""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))

from rss.xueqiu import XueqiuFetcher
from rss.xueqiu.formatter import feed_to_markdown, feed_to_json


def main(limit: int = 15, usergroup_id: int = -1, cookie: str = "", fmt: str = "markdown"):
    cookie = cookie or os.environ.get("XUEQIU_COOKIES", "")
    if not cookie:
        print("错误: 需要设置 XUEQIU_COOKIES 环境变量或通过 --cookie 传入", file=sys.stderr)
        sys.exit(1)

    with XueqiuFetcher(cookie=cookie) as f:
        feed = f.timeline(usergroup_id=usergroup_id, limit=limit)
        if fmt == "json":
            print(feed_to_json(feed))
        else:
            print(feed_to_markdown(feed))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="雪球用户关注时间线")
    parser.add_argument("-n", "--limit", type=int, default=15)
    parser.add_argument("-g", "--group", type=int, default=-1,
                        help="用户组 ID (-1=全部, -2=关注精选, 1=自定义第1组)")
    parser.add_argument("-c", "--cookie", default="", help="雪球 Cookie")
    parser.add_argument("-f", "--format", choices=["markdown", "json"], default="markdown")
    args = parser.parse_args()
    main(limit=args.limit, usergroup_id=args.group, cookie=args.cookie, fmt=args.format)
