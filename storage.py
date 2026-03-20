import json

class DataStorage:
    """数据持久化模块（已支持缓存持久化）"""
    FILE_NAME = "fund_data.json"

    @staticmethod
    def save(holdings, watchlist, fund_cache=None, stock_cache=None):
        try:
            data = {
                'holdings': holdings,
                'watchlist': watchlist,
                'fund_cache': fund_cache or {},
                'stock_cache': stock_cache or {}
            }
            with open(DataStorage.FILE_NAME, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"保存失败: {e}")
            return False

    @staticmethod
    def load():
        try:
            with open(DataStorage.FILE_NAME, "r", encoding="utf-8") as f:
                data = json.load(f)
            return (
                data.get('holdings', []),
                data.get('watchlist', []),
                data.get('fund_cache', {}),
                data.get('stock_cache', {})
            )
        except:
            return [], [], {}, {}