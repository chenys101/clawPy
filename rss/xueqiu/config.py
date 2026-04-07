"""雪球模块配置"""

import os

# 雪球根 URL
ROOT_URL = "https://xueqiu.com"

# 蛋卷基金 URL
DANJUAN_URL = "https://danjuanapp.com"

# Cookie 配置 (用于需要登录的路由: timeline, user_stock)
# 设置环境变量 XUEQIU_COOKIES 或在 .env 中配置
XUEQIU_COOKIES = os.environ.get("XUEQIU_COOKIES", "cookiesu=761774922542443; u=3937380511; device_id=6c581c052381fa9934757e64c66b688e; HMACCOUNT=C0290B1EE21C5981; smidV2=20260331100225e34aab5dff9887fb06b2cba52a819e3c006f51f922f53fee0; xq_is_login=1; Hm_lvt_1db88642e346389874251b5a1eded6e3=1774922545; Hm_lpvt_1db88642e346389874251b5a1eded6e3=1774923632; .thumbcache_f24b8bbe5a5934237bbc0eda20c1b6e7=NPjIJJyNWeib0v+4TbObF0mBSHUZjY2QbEtGQPY3uwj7vDY+Lkczg+/AStK+RskIo1sYbfhij9TFR37Wpl3YGg%3D%3D; ssxmod_itna=1-QqUxgDcDnDRWG=Ki7G7QDRWWoDKo7jxGRDl4BtrD2DIM47=GF7DCO7ISg_m_Gi202qKNKlG4o4CYhDDsWii4GzDiqKGhDBeo73DGwRvNiYIDPvQtCn4PKQ=i2QhPQMRAEIUQhcwGuyqCw4DEix_Cuit7boPYxDIDY=DCqGSDDNDDERUzDGXzGrKxG6ix0tD8qDBzearDGpdxB=DmMRaznn5qa4OO4GIeOPoYhxP7_75pnRQynTKafoxEAdqWGw_7W0XlbtPY7BU/rhxKs5bWSCbDDfRrHw5YhmUKU7_xe0Y7SZ4K_w2SSG10G1nwsemVxvyhDq7GNrDMYip0GUYD; ssxmod_itna2=1-QqUxgDcDnDRWG=Ki7G7QDRWWoDKo7jxGRDl4BtrD2DIM47=GF7DCO7ISg_m_Gi202qKNKlG4o4CYxD3bqAQGmx4D0x03Kj/QfbbmW4z5w1Z/Pm3x3B/RtQ5xD")

# 默认请求条数
DEFAULT_PAGE_SIZE = 20

# 默认 User-Agent
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/122.0.0.0 Safari/537.36"
)

# 动态类型映射 (借鉴 RSSHub user.ts)
POST_TYPE_MAP = {
    10: "全部",
    0: "原发布",
    2: "长文",
    4: "问答",
    9: "热门",
    11: "交易",
}

# 股票信息类型映射
STOCK_INFO_TYPE_MAP = {
    "announcement": "公告",
    "news": "自选股新闻",
    "research": "研报",
    "all": "all",
}
