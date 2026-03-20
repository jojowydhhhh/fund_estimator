"""
性能优化配置开关
可以根据需要动态启用/禁用优化功能，便于调试和回滚
"""

# 异步加载开关
ENABLE_ASYNC_LOADING = True

# 并发请求开关
ENABLE_CONCURRENT_FETCH = True

# 增量更新开关
ENABLE_INCREMENTAL_UPDATE = True

# 性能监控开关
ENABLE_PERFORMANCE_MONITOR = False

# 缓存配置
CACHE_CONFIG = {
    # 基金数据缓存时间（秒），30分钟=1800秒
    'fund_cache_ttl': 1800,

    # 股票数据缓存时间（秒），2分钟=120秒
    'stock_cache_ttl': 120,

    # 缓存最大大小（条目数），0表示无限制
    'max_cache_size': 1000,

    # LRU淘汰策略
    'enable_lru': True,
}

# 并发配置
CONCURRENCY_CONFIG = {
    # 最大线程数用于股票数据获取
    'max_stock_workers': 10,

    # 最大线程数用于基金数据获取
    'max_fund_workers': 5,

    # 请求超时时间（秒）
    'request_timeout': 10,
}

# 网络请求配置
NETWORK_CONFIG = {
    # 股票请求最小间隔（秒）
    'min_stock_interval': 0.3,

    # 基金请求最小间隔（秒）
    'min_fund_interval': 0.4,

    # 最大重试次数
    'max_retries': 3,

    # 重试延迟（秒）
    'retry_delay': 1.0,
}

# UI配置
UI_CONFIG = {
    # 加载动画显示时间（毫秒）
    'loading_delay': 100,

    # 刷新间隔（秒），0表示不自动刷新
    'auto_refresh_interval': 60,

    # 增量更新批处理大小
    'batch_update_size': 50,
}