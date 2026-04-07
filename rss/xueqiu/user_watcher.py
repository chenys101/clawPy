"""
雪球用户帖子监控器

数据结构:
  data/user.json       — 用户中心，以 昵称为 key 存储完整用户资料
  data/watch_user.json — 监听列表，只存需要监听的昵称
  data/posts_{id}.json — 每个用户最新帖子（独立文件）
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from loguru import logger

from .fetcher import XueqiuFetcher
from .parser import strip_html_tags

CST = timezone(timedelta(hours=8))

DEFAULT_DATA_DIR = Path(__file__).parent / "data"
USER_CENTER_PATH = DEFAULT_DATA_DIR / "user.json"
WATCH_LIST_PATH = DEFAULT_DATA_DIR / "watch_user.json"


class UserWatcher:
    """雪球用户帖子监控器"""

    def __init__(
        self,
        data_dir: str | Path = DEFAULT_DATA_DIR,
        max_posts: int = 20,
    ):
        self.data_dir = Path(data_dir)
        self.user_center_path = self.data_dir / "user.json"
        self.watch_list_path = self.data_dir / "watch_user.json"
        self.max_posts = max_posts
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # ----------------------------------------------------------------
    # watch_user.json — 监听列表（只存昵称）
    # ----------------------------------------------------------------

    def load_watch_list(self) -> list[str]:
        """加载监听用户昵称列表"""
        if not self.watch_list_path.exists():
            logger.warning(f"监听列表不存在: {self.watch_list_path}")
            return []
        with open(self.watch_list_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_watch_list(self, nicknames: list[str]):
        """保存监听用户昵称列表"""
        with open(self.watch_list_path, "w", encoding="utf-8") as f:
            json.dump(nicknames, f, ensure_ascii=False, indent=2)
        logger.info(f"监听列表已保存: {self.watch_list_path} ({len(nicknames)} 人)")

    # ----------------------------------------------------------------
    # user.json — 用户中心（昵称 → 完整资料）
    # ----------------------------------------------------------------

    def load_user_center(self) -> dict[str, dict]:
        """加载用户中心 {昵称: 用户资料}"""
        if not self.user_center_path.exists():
            return {}
        with open(self.user_center_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_user_center(self, user_center: dict[str, dict]):
        """保存用户中心"""
        with open(self.user_center_path, "w", encoding="utf-8") as f:
            json.dump(user_center, f, ensure_ascii=False, indent=2)
        logger.info(f"用户中心已保存: {self.user_center_path} ({len(user_center)} 人)")

    def get_user_info(self, nickname: str) -> dict | None:
        """按昵称查询用户资料"""
        return self.load_user_center().get(nickname)

    def _build_user_info(self, search_result: dict) -> dict:
        """从搜索结果构建用户资料"""
        now = datetime.now(CST).isoformat()
        user = search_result.get("user", search_result)
        profile_images = user.get("profile_image_url", "")
        # 取最小尺寸的头像
        avatar = ""
        if profile_images:
            parts = profile_images.split(",")
            for p in parts:
                if "!30x30" in p or "!50x50" in p:
                    avatar = p
                    break
            if not avatar:
                avatar = parts[0]

        return {
            "user_id": str(user.get("id", "")),
            "screen_name": user.get("screen_name", ""),
            "description": user.get("description", ""),
            "followers_count": user.get("followers_count", 0),
            "friends_count": user.get("friends_count", 0),
            "status_count": user.get("status_count", 0),
            "verified": user.get("verified", False),
            "profile_image_url": avatar,
            "resolved_at": now,
        }

    def resolve_user(self, nickname: str, fetcher: XueqiuFetcher) -> dict | None:
        """
        确保用户中心有该用户的完整资料。
        如果没有，自动搜索雪球并写入 user.json。
        返回用户资料 dict，失败返回 None。
        """
        user_center = self.load_user_center()
        if nickname in user_center:
            info = user_center[nickname]
            if info.get("user_id"):
                return info

        logger.info(f"搜索用户: {nickname}")
        result = fetcher.search_user(nickname)
        if not result:
            logger.error(f"未找到用户: {nickname}")
            return None

        info = self._build_user_info(result)
        screen_name = info["screen_name"] or nickname
        user_center[screen_name] = info
        self.save_user_center(user_center)
        logger.info(
            f"用户已入库: {screen_name} (ID: {info['user_id']}, "
            f"粉丝: {info['followers_count']})"
        )
        return info

    def resolve_all(self, fetcher: XueqiuFetcher) -> list[dict]:
        """解析监听列表中所有缺失的用户资料，返回 [用户资料, ...]"""
        watch_list = self.load_watch_list()
        if not watch_list:
            logger.warning("监听列表为空，请配置 data/watch_user.json")
            return []

        results = []
        for nickname in watch_list:
            info = self.resolve_user(nickname, fetcher)
            if info:
                results.append(info)
            else:
                logger.warning(f"跳过无法解析的用户: {nickname}")
        return results

    # ----------------------------------------------------------------
    # 帖子拉取与存储
    # ----------------------------------------------------------------

    def _posts_path(self, user_id: str) -> Path:
        return self.data_dir / f"posts_{user_id}.json"

    def load_user_posts(self, user_id: str) -> list[dict]:
        path = self._posts_path(user_id)
        if not path.exists():
            return []
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f).get("posts", [])

    def save_user_posts(self, user_id: str, nickname: str, posts: list[dict]):
        path = self._posts_path(user_id)
        data = {
            "user_id": user_id,
            "nickname": nickname,
            "updated_at": datetime.now(CST).isoformat(),
            "post_count": len(posts),
            "posts": posts,
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"[{nickname}] 已保存 {len(posts)} 条帖子 -> {path}")

    def fetch_user_posts(
        self, fetcher: XueqiuFetcher, user_id: str, nickname: str = ""
    ) -> list[dict]:
        """拉取单个用户最新帖子并保存"""
        try:
            data = fetcher._browser_fetch_json(
                f"/v4/statuses/user_timeline.json?user_id={user_id}&type=10"
            )
        except Exception as e:
            logger.error(f"[{nickname}] 拉取失败: {e}")
            return []

        statuses = data.get("statuses", [])
        statuses = [s for s in statuses if s.get("mark") != 1]

        posts = []
        for item in statuses[:self.max_posts]:
            created_at = item.get("created_at")
            if isinstance(created_at, (int, float)):
                if created_at > 1e12:
                    created_at = created_at / 1000
                dt = datetime.fromtimestamp(created_at, tz=CST)
            else:
                dt = None

            text = item.get("text", "")
            retweeted = item.get("retweeted_status")
            retweeted_text = ""
            if retweeted:
                ru = retweeted.get("user", {}).get("screen_name", "")
                rd = retweeted.get("description", "")
                retweeted_text = f"\n转发 @{ru}: {rd}"

            posts.append({
                "id": str(item.get("id", "")),
                "title": item.get("title") or strip_html_tags(text),
                "text": strip_html_tags(text + retweeted_text),
                "raw_html": text,
                "link": f"https://xueqiu.com{item.get('target', '')}",
                "created_at": dt.isoformat() if dt else "",
            })

        self.save_user_posts(user_id, nickname or user_id, posts)
        return posts

    # ----------------------------------------------------------------
    # 批量拉取
    # ----------------------------------------------------------------

    def fetch_all(self, fetcher: XueqiuFetcher = None):
        """拉取所有监听用户的最新帖子"""
        close = fetcher is None
        if fetcher is None:
            fetcher = XueqiuFetcher()
        try:
            user_infos = self.resolve_all(fetcher)
            if not user_infos:
                return

            total = 0
            for info in user_infos:
                user_id = info["user_id"]
                nickname = info["screen_name"]
                posts = self.fetch_user_posts(fetcher, user_id, nickname)
                total += len(posts)

            logger.info(f"完成: {len(user_infos)} 个用户, {total} 条帖子")
        finally:
            if close:
                fetcher.close()

    def watch(self, interval_seconds: int = 300, fetcher: XueqiuFetcher = None):
        """定时周期拉取"""
        logger.info(
            f"启动定时监控，间隔 {interval_seconds}s，"
            f"用户中心: {self.user_center_path}，"
            f"监听: {self.watch_list_path}"
        )
        close = fetcher is None
        if fetcher is None:
            fetcher = XueqiuFetcher()
        try:
            while True:
                self.fetch_all(fetcher)
                logger.info(f"下次拉取: {interval_seconds}s 后...")
                time.sleep(interval_seconds)
        except KeyboardInterrupt:
            logger.info("用户中断，停止监控")
        finally:
            if close:
                fetcher.close()

    # ----------------------------------------------------------------
    # 数据查询
    # ----------------------------------------------------------------

    def get_user_data(self, user_id: str) -> dict | None:
        """获取某用户的帖子数据"""
        path = self._posts_path(user_id)
        if not path.exists():
            return None
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def get_all_user_data(self) -> list[dict]:
        """获取所有已保存的用户帖子数据"""
        results = []
        for path in sorted(self.data_dir.glob("posts_*.json")):
            with open(path, "r", encoding="utf-8") as f:
                results.append(json.load(f))
        return results

    def get_new_posts_since(self, user_id: str, since_iso: str) -> list[dict]:
        """获取某用户在某时间之后的帖子"""
        data = self.get_user_data(user_id)
        if not data:
            return []
        return [p for p in data.get("posts", []) if p.get("created_at", "") > since_iso]
