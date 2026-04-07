"""雪球用户帖子监控 CLI

用法:
  python watch_users.py              # 拉取所有监听用户帖子（一次性）
  python watch_users.py --watch      # 启动定时监控（默认 5 分钟间隔）
  python watch_users.py --interval 60 # 每 60 秒拉取一次
  python watch_users.py --list       # 列出监听用户及帖子状态
  python watch_users.py --show 4629503914  # 查看某用户帖子
  python watch_users.py --add "新用户昵称"  # 添加到监听列表
  python watch_users.py --remove "昵称"     # 从监听列表移除
  python watch_users.py --users      # 查看用户中心全部数据
"""
from __future__ import annotations

import argparse
import json
import sys

sys.path.insert(0, ".")
from clawPy.rss.xueqiu.user_watcher import UserWatcher


def cmd_fetch(watcher: UserWatcher):
    watcher.fetch_all()


def cmd_watch(watcher: UserWatcher, interval: int):
    watcher.watch(interval_seconds=interval)


def cmd_list(watcher: UserWatcher):
    """列出监听用户及帖子状态"""
    watch_list = watcher.load_watch_list()
    if not watch_list:
        print("监听列表为空，请编辑 data/watch_user.json 或使用 --add 添加。")
        return

    user_center = watcher.load_user_center()
    print(f"{'昵称':<20} {'ID':<14} {'粉丝':>6}  {'帖子数':>6}  {'最后更新'}")
    print("-" * 78)
    for nickname in watch_list:
        info = user_center.get(nickname, {})
        user_id = info.get("user_id", "")
        followers = info.get("followers_count", "-")
        posts_data = watcher.get_user_data(user_id) if user_id else None
        count = posts_data.get("post_count", 0) if posts_data else 0
        updated = posts_data.get("updated_at", "未拉取") if posts_data else "未拉取"
        if updated != "未拉取":
            updated = updated.replace("T", " ")[:19]
        print(f"{nickname:<20} {user_id:<14} {followers:>6}  {count:>6}  {updated}")


def cmd_show(watcher: UserWatcher, user_id: str):
    """查看某用户帖子"""
    data = watcher.get_user_data(user_id)
    if not data:
        print(f"未找到用户 {user_id} 的帖子数据，请先拉取。")
        return

    nickname = data.get("nickname", user_id)
    posts = data.get("posts", [])
    print(f"用户: {nickname} (ID: {user_id})")
    print(f"更新时间: {data.get('updated_at', '')}")
    print(f"帖子数: {len(posts)}")
    print("=" * 70)

    for i, post in enumerate(posts, 1):
        created = post.get("created_at", "").replace("T", " ")[:19]
        title = post.get("title", "")[:60]
        text = post.get("text", "")[:150]
        link = post.get("link", "")
        print(f"\n【{i}】{created}  {title}")
        print(f"    {text}")
        print(f"    {link}")


def cmd_add(watcher: UserWatcher, nickname: str):
    """添加用户到监听列表"""
    watch_list = watcher.load_watch_list()
    if nickname in watch_list:
        # 检查用户中心是否已有资料
        info = watcher.get_user_info(nickname)
        uid = info.get("user_id", "未解析") if info else "未解析"
        print(f"用户 '{nickname}' 已在监听列表中 (ID: {uid})")
        return

    watch_list.append(nickname)
    watcher.save_watch_list(watch_list)
    print(f"已添加到监听列表: {nickname} (下次拉取时自动解析 user_id 并完善用户中心)")


def cmd_remove(watcher: UserWatcher, nickname: str):
    """从监听列表移除用户"""
    watch_list = watcher.load_watch_list()
    if nickname not in watch_list:
        print(f"监听列表中无此用户: {nickname}")
        return

    watch_list.remove(nickname)
    watcher.save_watch_list(watch_list)
    print(f"已从监听列表移除: {nickname}")


def cmd_users(watcher: UserWatcher):
    """查看用户中心全部数据"""
    user_center = watcher.load_user_center()
    if not user_center:
        print("用户中心为空。")
        return

    print(f"用户中心 ({len(user_center)} 人):")
    print("-" * 60)
    for nickname, info in user_center.items():
        print(f"  {nickname}")
        print(f"    ID: {info.get('user_id', '')}")
        print(f"    粉丝: {info.get('followers_count', 0)}  关注: {info.get('friends_count', 0)}  帖子: {info.get('status_count', 0)}")
        print(f"    简介: {info.get('description', '')[:80]}")
        print(f"    解析时间: {info.get('resolved_at', '')}")
        print()


def main():
    parser = argparse.ArgumentParser(description="雪球用户帖子监控")
    parser.add_argument("--watch", action="store_true", help="启动定时监控")
    parser.add_argument("--interval", type=int, default=300, help="监控间隔秒数")
    parser.add_argument("--list", action="store_true", help="列出监听用户状态")
    parser.add_argument("--show", type=str, help="查看某用户帖子 (user_id)")
    parser.add_argument("--add", type=str, help="添加用户到监听列表")
    parser.add_argument("--remove", type=str, help="从监听列表移除用户")
    parser.add_argument("--users", action="store_true", help="查看用户中心")
    parser.add_argument("--data-dir", type=str, help="自定义数据目录")

    args = parser.parse_args()
    kwargs = {}
    if args.data_dir:
        kwargs["data_dir"] = args.data_dir

    watcher = UserWatcher(**kwargs)

    if args.add:
        cmd_add(watcher, args.add)
    elif args.remove:
        cmd_remove(watcher, args.remove)
    elif args.list:
        cmd_list(watcher)
    elif args.show:
        cmd_show(watcher, args.show)
    elif args.users:
        cmd_users(watcher)
    elif args.watch:
        cmd_watch(watcher, args.interval)
    else:
        cmd_fetch(watcher)


if __name__ == "__main__":
    main()
