import akshare as ak
import pandas as pd
import requests
import numpy as np
import time
import re
import concurrent.futures
from datetime import datetime, date
from io import StringIO

try:
    from config import ENABLE_CONCURRENT_FETCH, CONCURRENCY_CONFIG, NETWORK_CONFIG, CACHE_CONFIG
except ImportError:
    # 如果config.py不存在，使用默认值
    ENABLE_CONCURRENT_FETCH = True
    CONCURRENCY_CONFIG = {'max_stock_workers': 10, 'request_timeout': 10}
    NETWORK_CONFIG = {'min_stock_interval': 0.3, 'max_retries': 3}
    CACHE_CONFIG = {'stock_cache_ttl': 120}


class FundFetcher:
    """基金数据获取、估值计算、缓存核心模块"""

    def __init__(self):
        self.cache = {}                    # 基金估值缓存 + 名称缓存
        self.stock_cache = {}              # 股票实时涨跌缓存：{code: (change, name, timestamp)}
        self.min_request_interval = NETWORK_CONFIG.get('min_stock_interval', 0.3)    # 股票请求最小间隔（秒）

        # 并发执行器
        self.executor = None
        if ENABLE_CONCURRENT_FETCH:
            max_workers = CONCURRENCY_CONFIG.get('max_stock_workers', 10)
            self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)

    def get_fund_name(self, code):
        if code in self.cache and self.cache[code].get('name'):
            return self.cache[code]['name']
        try:
            df = ak.fund_name_em()
            match = df[df['基金代码'] == code]
            name = match['基金简称'].values[0] if not match.empty else "未知基金"
            if code not in self.cache:
                self.cache[code] = {}
            self.cache[code]['name'] = name
            return name
        except:
            return "未知基金"

    def get_latest_nav(self, code):
        try:
            df = ak.fund_open_fund_info_em(symbol=code, indicator="单位净值走势")
            if df.empty:
                df = ak.fund_open_fund_info_em(symbol=code, indicator="累计净值走势")
            
            if df.empty or len(df) < 2:
                return None, None, None

            date_col = next((c for c in ['日期', 'date', '净值日期', '交易日期'] if c in df.columns), None)
            nav_col = next((c for c in ['单位净值', '单位净值(元)', '净值', '累计净值', '累计净值(元)'] if c in df.columns), None)
            
            if not date_col or not nav_col:
                return None, None, None

            df = df.sort_values(by=date_col)
            last_nav = float(df[nav_col].iloc[-2])
            latest_nav = float(df[nav_col].iloc[-1])
            latest_date_str = df[date_col].iloc[-1]
            
            if isinstance(latest_date_str, str):
                try:
                    latest_date = datetime.strptime(latest_date_str, '%Y-%m-%d').date()
                except:
                    latest_date = date.today()
            elif hasattr(latest_date_str, 'date'):
                latest_date = latest_date_str.date()
            else:
                latest_date = latest_date_str
            
            return last_nav, latest_nav, latest_date
        except:
            return None, None, None

    def get_fund_holdings(self, code):
        code = str(code).zfill(6)
        url = f"http://fundf10.eastmoney.com/FundArchivesDatas.aspx?type=jjcc&code={code}&topline=10"
        
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': f'http://fundf10.eastmoney.com/ccmx_{code}.html'
        }

        try:
            time.sleep(0.4)
            resp = requests.get(url, headers=headers, timeout=10)
            resp.raise_for_status()
            text = resp.text
            
            # 1. 提取 content
            match = re.search(r'content:"(.*?)"', text, re.DOTALL)
            if not match:
                return pd.DataFrame(), "无content数据"
            
            table_html = match.group(1).replace('\\"', '"').replace('\\/', '/')
            
            # 2. 提取报告期
            date_match = re.search(r'(\d{4}年\d{1,2}季度|\d{4}-\d{2}-\d{2})', table_html)
            report_date = date_match.group(1) if date_match else "最新持仓"
            
            # 3. 解析表格
            dfs = pd.read_html(StringIO(f"<table>{table_html}</table>"))
            if not dfs:
                return pd.DataFrame(), report_date
            
            df = dfs[0]
            
            # ================== 核心修复逻辑 ==================
            # 策略：先尝试精确匹配列名，失败则按位置索引硬编码
            
            # 获取所有列名（清洗掉换行和空格）
            cols = [str(c).replace('\n', '').replace('\r', '').strip() for c in df.columns]
            
            col_map = {}
            
            # 精确匹配优先
            for i, col_text in enumerate(cols):
                if col_text == "股票代码":
                    col_map['code'] = df.columns[i]
                elif col_text == "股票名称":
                    col_map['name'] = df.columns[i]
                elif "占净值" in col_text and "比例" in col_text:
                    col_map['ratio'] = df.columns[i]
                elif "持股数" in col_text or "数量" in col_text:
                    col_map['shares'] = df.columns[i]
                elif "持仓市值" in col_text or "市值" in col_text:
                    col_map['market_value'] = df.columns[i]
            
            # 如果精确匹配缺失，使用位置索引兜底 (根据观察到的HTML结构)
            # 结构通常是: 序号, 股票代码, 股票名称, 最新价, 涨跌幅, 资讯, 占净值比例, 持股数, 持仓市值
            if 'code' not in col_map and len(cols) > 1:
                col_map['code'] = df.columns[1] # 第2列通常是代码
            if 'name' not in col_map and len(cols) > 2:
                col_map['name'] = df.columns[2] # 第3列通常是名称
            if 'ratio' not in col_map and len(cols) > 6:
                col_map['ratio'] = df.columns[6] # 第7列通常是比例
            if 'shares' not in col_map and len(cols) > 7:
                col_map['shares'] = df.columns[7] # 第8列通常是持股数
            if 'market_value' not in col_map and len(cols) > 8:
                col_map['market_value'] = df.columns[8] # 第9列通常是市值
            
            # 验证必需列
            if 'code' not in col_map or 'name' not in col_map or 'ratio' not in col_map:
                return pd.DataFrame(), report_date + f" (列识别失败: code={col_map.get('code')}, name={col_map.get('name')})"
            
            # 4. 构建结果
            result = pd.DataFrame()
            
            # 处理代码：提取纯数字
            result['股票代码'] = df[col_map['code']].astype(str).str.replace(r'\D', '', regex=True).str.zfill(6)
            
            # 处理名称：提取纯文本，去掉可能残留的<a>标签
            # 使用正则提取 > 和 < 之间的内容，或者直接用 .str.strip() 清理
            name_series = df[col_map['name']].astype(str)
            # 简单粗暴的清理：如果包含HTML标签，尝试提取标签内文本
            result['股票名称'] = name_series.str.replace(r'<[^>]+>', '', regex=True).str.strip()
            
            # 处理比例
            ratio_series = df[col_map['ratio']].astype(str).str.replace('%', '').str.replace(',', '').str.replace(' ', '')
            result['占净值比例'] = pd.to_numeric(ratio_series, errors='coerce') / 100
            
            # 5. 严格的数据验证
            # 检查名称列是否全是数字（这是之前的bug特征）
            all_numeric_names = result['股票名称'].str.replace('.', '').replace('-', '').str.isdigit().all()
            
            if all_numeric_names and len(result) > 0:
                # 如果名称全是数字，说明列匹配肯定错了，返回空
                return pd.DataFrame(), report_date + " (解析异常:名称列匹配错误)"
            
            # 过滤无效行
            result = result[result['占净值比例'] > 0]
            result = result[result['股票代码'].str.len() == 6]
            result = result.head(10).reset_index(drop=True)
            
            return result, report_date

        except Exception as e:
            print(f"[ERROR] get_fund_holdings 异常: {e}")
            import traceback
            traceback.print_exc()
            return pd.DataFrame(), "抓取失败"


    def batch_get_stock_changes(self, stock_codes):
        """
        批量获取股票涨跌数据
        返回字典 {stock_code: (change, name)}
        """
        if not ENABLE_CONCURRENT_FETCH or not self.executor:
            # 如果不启用并发，串行获取
            results = {}
            for code in stock_codes:
                change, name = self.get_stock_realtime_change(code, "")
                results[code] = (change, name)
            return results

        # 并发获取
        results = {}
        stock_codes = list(set(stock_codes))  # 去重

        # 过滤已缓存的股票
        uncached_codes = []
        current_time = time.time()
        cache_ttl = CACHE_CONFIG.get('stock_cache_ttl', 120)

        for code in stock_codes:
            if code in self.stock_cache:
                cached_change, cached_name, timestamp = self.stock_cache[code]
                if current_time - timestamp < cache_ttl:
                    results[code] = (cached_change, cached_name)
                else:
                    uncached_codes.append(code)
            else:
                uncached_codes.append(code)

        if not uncached_codes:
            return results

        # 并发请求未缓存的股票
        timeout = CONCURRENCY_CONFIG.get('request_timeout', 10)

        # 提交任务
        future_to_code = {}
        for code in uncached_codes:
            future = self.executor.submit(self._get_stock_change_single, code)
            future_to_code[future] = code

        # 等待结果
        for future in concurrent.futures.as_completed(future_to_code):
            code = future_to_code[future]
            try:
                change, name = future.result(timeout=timeout)
                results[code] = (change, name)
            except concurrent.futures.TimeoutError:
                # 超时，使用默认值
                results[code] = (0.0, "")
                print(f"获取股票 {code} 数据超时")
            except Exception as e:
                # 其他异常，使用默认值
                results[code] = (0.0, "")
                print(f"获取股票 {code} 数据异常: {e}")

        return results

    def _get_stock_change_single(self, stock_code):
        """
        内部方法：单个股票数据获取，供批量方法使用
        不包含缓存检查，直接进行网络请求
        """
        try:
            secid = f"1.{stock_code}" if stock_code.startswith('6') else f"0.{stock_code}"
            url = f"http://push2.eastmoney.com/api/qt/stock/get?secid={secid}&fields=f170,f43,f169,f58"
            headers = {'User-Agent': 'Mozilla/5.0'}

            time.sleep(NETWORK_CONFIG.get('min_stock_interval', 0.3))
            resp = requests.get(url, headers=headers, timeout=3)
            data = resp.json()

            if 'data' in data and 'f170' in data['data'] and data['data']['f170'] is not None:
                change = float(data['data']['f170']) / 10000.0
                if abs(change) > 0.20:
                    change = 0.0
                name = data['data'].get('f58', '')

                # 更新缓存
                self.stock_cache[stock_code] = (change, name, time.time())
                return change, name
            else:
                return 0.0, ""
        except Exception:
            return 0.0, ""

    def get_stock_realtime_change(self, stock_code, stock_name=""):
        if not stock_code or len(stock_code) != 6:
            return 0.0, stock_name
        
        current_time = time.time()
        
        if stock_code in self.stock_cache:
            cached_change, cached_name, timestamp = self.stock_cache[stock_code]
            if current_time - timestamp < self.min_request_interval:
                return cached_change, cached_name
        
        try:
            secid = f"1.{stock_code}" if stock_code.startswith('6') else f"0.{stock_code}"
            url = f"http://push2.eastmoney.com/api/qt/stock/get?secid={secid}&fields=f170,f43,f169,f58"
            headers = {'User-Agent': 'Mozilla/5.0'}
            
            time.sleep(0.3)
            resp = requests.get(url, headers=headers, timeout=3)
            data = resp.json()
            
            if 'data' in data and 'f170' in data['data'] and data['data']['f170'] is not None:
                change = float(data['data']['f170']) / 10000.0
                if abs(change) > 0.20:
                    change = 0.0
                name = stock_name or data['data'].get('f58', '')
                
                self.stock_cache[stock_code] = (change, name, current_time)
                return change, name
            else:
                if stock_code in self.stock_cache:
                    return self.stock_cache[stock_code][0], self.stock_cache[stock_code][1]
                return 0.0, stock_name
                
        except:
            if stock_code in self.stock_cache:
                return self.stock_cache[stock_code][0], self.stock_cache[stock_code][1]
            return 0.0, stock_name

    def estimate_fund(self, code):
        last_nav, latest_nav, latest_date = self.get_latest_nav(code)
        
        if last_nav is None or latest_nav is None:
            return None, None, None, 0.0

        holdings_df, _ = self.get_fund_holdings(code)
        
        today = date.today()
        is_today_updated = (latest_date is not None and latest_date == today)
        
        if is_today_updated:
            final_nav = latest_nav
            pct = ((latest_nav - last_nav) / last_nav * 100) if last_nav != 0 else 0.0
        else:
            if holdings_df.empty:
                final_nav = latest_nav
                pct = 0.0
            else:
                # 批量获取所有持仓股票的涨跌数据
                stock_codes = holdings_df['股票代码'].tolist()
                if ENABLE_CONCURRENT_FETCH and len(stock_codes) > 1:
                    # 使用批量获取
                    stock_changes = self.batch_get_stock_changes(stock_codes)
                    changes = []
                    weights = []
                    for _, row in holdings_df.iterrows():
                        code = row['股票代码']
                        if code in stock_changes:
                            ch, _ = stock_changes[code]
                        else:
                            ch = 0.0
                        changes.append(ch)
                        weights.append(row['占净值比例'])
                else:
                    # 串行获取
                    changes = []
                    weights = []
                    for _, row in holdings_df.iterrows():
                        ch, _ = self.get_stock_realtime_change(row['股票代码'], row.get('股票名称', ''))
                        changes.append(ch)
                        weights.append(row['占净值比例'])

                total_w = sum(weights)
                est_change = np.average(changes, weights=weights) if total_w >= 0.01 else 0.0
                final_nav = latest_nav * (1 + est_change)
                pct = est_change * 100

        return last_nav, latest_nav, final_nav, pct

    @staticmethod
    def is_trading_time():
        now = datetime.now()
        is_trading_day = now.weekday() < 5
        is_trading_hours = (9 <= now.hour < 15) or (now.hour == 15 and now.minute <= 30)
        return is_trading_day and is_trading_hours