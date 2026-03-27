"""
配置文件
"""

# 数据库路径
DB_PATH = "/workspace/stock_data.db"

# 日志路径
LOG_PATH = "/workspace/logs"

# 并发线程数
MAX_WORKERS = 20

# RPS计算周期配置（天数）
RPS_PERIODS = [120, 250]

# 高RPS阈值
HIGH_RPS_THRESHOLD = 80
EXCELLENT_RPS_THRESHOLD = 90

# 数据源配置
# 可选值: None (默认自动选择), 'tencent' (腾讯财经), 'eastmoney' (东方财富),
#         'sina' (新浪), 'yahoo', 'tdx' (通达信), 'baostock'
PREFERRED_DATA_SOURCE = 'tencent'
