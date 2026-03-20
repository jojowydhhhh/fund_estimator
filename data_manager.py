"""
数据管理层 - 统一管理数据获取、缓存、更新
（阶段2实现）

设计目标：
1. 分离数据逻辑和UI逻辑
2. 统一数据更新机制
3. 实现观察者模式，UI组件订阅数据变化
4. 提供统一的缓存管理
"""

import threading
import time
from typing import Dict, List, Any, Callable, Optional
from datetime import datetime

try:
    from fetcher import FundFetcher
    from storage import DataStorage
    from config import CACHE_CONFIG, CONCURRENCY_CONFIG
except ImportError:
    # 如果模块不存在，定义空类供导入
    class FundFetcher:
        pass

    class DataStorage:
        pass

    CACHE_CONFIG = {}
    CONCURRENCY_CONFIG = {}


class DataManager:
    """数据管理器 - 统一管理基金数据"""

    def __init__(self):
        self.fetcher = FundFetcher()
        self._observers = []  # 观察者列表
        self._lock = threading.RLock()  # 线程锁

        # 数据状态
        self.holdings = []
        self.watchlist = []
        self.last_update_time = None
        self.is_loading = False

    def add_observer(self, callback: Callable[[str, Any], None]):
        """添加观察者"""
        with self._lock:
            if callback not in self._observers:
                self._observers.append(callback)

    def remove_observer(self, callback: Callable[[str, Any], None]):
        """移除观察者"""
        with self._lock:
            if callback in self._observers:
                self._observers.remove(callback)

    def _notify_observers(self, event_type: str, data: Any = None):
        """通知所有观察者"""
        with self._lock:
            for callback in self._observers:
                try:
                    callback(event_type, data)
                except Exception as e:
                    print(f"观察者回调异常: {e}")

    def load_data(self):
        """加载数据"""
        self.is_loading = True
        self._notify_observers('loading_started')

        try:
            # 加载本地数据
            self.holdings, self.watchlist, fund_cache, stock_cache = DataStorage.load()
            self.fetcher.cache = fund_cache
            self.fetcher.stock_cache = stock_cache

            self._notify_observers('data_loaded', {
                'holdings': self.holdings,
                'watchlist': self.watchlist
            })

        except Exception as e:
            self._notify_observers('load_error', str(e))

        finally:
            self.is_loading = False
            self._notify_observers('loading_finished')

    def save_data(self):
        """保存数据"""
        try:
            DataStorage.save(
                self.holdings,
                self.watchlist,
                self.fetcher.cache,
                self.fetcher.stock_cache
            )
            self._notify_observers('data_saved')
        except Exception as e:
            self._notify_observers('save_error', str(e))

    def refresh_all(self, force: bool = False):
        """刷新所有数据"""
        if self.is_loading:
            return

        self.is_loading = True
        self._notify_observers('refresh_started')

        try:
            # 刷新持仓
            self._refresh_holdings(force)

            # 刷新自选
            self._refresh_watchlist(force)

            self.last_update_time = datetime.now()
            self._notify_observers('refresh_completed', {
                'time': self.last_update_time,
                'holdings': self.holdings,
                'watchlist': self.watchlist
            })

            # 自动保存
            self.save_data()

        except Exception as e:
            self._notify_observers('refresh_error', str(e))

        finally:
            self.is_loading = False

    def _refresh_holdings(self, force: bool):
        """刷新持仓数据"""
        # 这里应该实现具体的刷新逻辑
        # 目前只是调用fetcher的方法
        pass

    def _refresh_watchlist(self, force: bool):
        """刷新自选数据"""
        # 这里应该实现具体的刷新逻辑
        # 目前只是调用fetcher的方法
        pass

    def add_holding(self, code: str, shares: float, cost: float, group: str = '默认'):
        """添加持仓"""
        with self._lock:
            # 检查是否已存在
            for h in self.holdings:
                if h['code'] == code and h['group'] == group:
                    # 追加持仓
                    old_total = h['shares'] * h['cost']
                    h['shares'] += shares
                    h['cost'] = (old_total + cost * shares) / h['shares'] if h['shares'] > 0 else cost
                    break
            else:
                # 新增持仓
                name = self.fetcher.get_fund_name(code)
                new_holding = {
                    'code': code, 'name': name, 'shares': shares,
                    'cost': cost, 'group': group,
                    'last_nav': None, 'latest_nav': None, 'est_nav': None, 'est_pct': "-",
                    'history_profit': "-", 'today_profit': "-", 'market_value': "-"
                }
                self.holdings.append(new_holding)

            self._notify_observers('holding_updated', {'code': code, 'group': group})
            self.save_data()

    def remove_holding(self, code: str, group: str):
        """删除持仓"""
        with self._lock:
            original_count = len(self.holdings)
            self.holdings = [
                h for h in self.holdings
                if not (h['code'] == code and h['group'] == group)
            ]

            if len(self.holdings) < original_count:
                self._notify_observers('holding_removed', {'code': code, 'group': group})
                self.save_data()

    def add_to_watchlist(self, code: str):
        """添加到自选"""
        with self._lock:
            # 检查是否已存在
            if any(w['code'] == code for w in self.watchlist):
                return

            name = self.fetcher.get_fund_name(code)
            new_watch = {
                'code': code, 'name': name,
                'latest_nav': None, 'est_nav': None, 'est_pct': "-"
            }
            self.watchlist.append(new_watch)

            self._notify_observers('watchlist_updated', {'code': code})
            self.save_data()


# 单例实例
_instance = None

def get_data_manager() -> DataManager:
    """获取数据管理器单例"""
    global _instance
    if _instance is None:
        _instance = DataManager()
    return _instance


if __name__ == "__main__":
    # 简单测试
    dm = DataManager()

    # 添加测试观察者
    def test_observer(event_type, data):
        print(f"事件: {event_type}, 数据: {data}")

    dm.add_observer(test_observer)
    print("数据管理器初始化完成")