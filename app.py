import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext
import threading
from datetime import datetime, timedelta
import time
import queue

from fetcher import FundFetcher
from storage import DataStorage
from config import ENABLE_ASYNC_LOADING, UI_CONFIG, ENABLE_INCREMENTAL_UPDATE


class FundEstimatorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("基金实时估值预估器")
        self.root.geometry("900x800")
        self.root.resizable(True, True)

        # 数据结构
        self.holdings = []
        self.watchlist = []
        self.groups = ['组1', '组2', '组3']
        
        self.fetcher = FundFetcher()

        # 性能优化：异步数据加载
        if ENABLE_ASYNC_LOADING:
            self.loading_in_progress = True
            # 状态标签将在create_widgets中创建，这里先创建占位符
            self.status_label = None

            # 立即显示UI
            self.create_widgets()

            # 设置加载状态（create_widgets已经创建了status_label）
            if hasattr(self, 'status_label') and self.status_label:
                self.status_label.config(text="正在异步加载数据...")

            # 启动异步加载线程
            self.load_thread = threading.Thread(target=self.async_load_data, daemon=True)
            self.load_thread.start()

            # 定期检查加载状态
            self.root.after(UI_CONFIG.get('loading_delay', 100), self.check_loading_status)
        else:
            # 原有同步加载逻辑
            self.create_widgets()
            self.load_data()
            self.after_initial_load()

        self.running = True
        self.auto_refresh_thread = threading.Thread(target=self.auto_refresh, daemon=True)
        self.auto_refresh_thread.start()

        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def create_widgets(self):
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True)

        # === Tab1: 我的持仓 ===
        holdings_frame = ttk.Frame(notebook)
        notebook.add(holdings_frame, text="我的持仓")

        input_frame = tk.LabelFrame(holdings_frame, text="添加/追加持仓", padx=10, pady=5)
        input_frame.pack(fill=tk.X, pady=5)

        tk.Label(input_frame, text="基金代码:").grid(row=0, column=0, sticky="e")
        self.hold_code_entry = tk.Entry(input_frame, width=15)
        self.hold_code_entry.grid(row=0, column=1)

        tk.Label(input_frame, text="份额:").grid(row=1, column=0, sticky="e")
        self.hold_shares_entry = tk.Entry(input_frame, width=15)
        self.hold_shares_entry.grid(row=1, column=1)

        tk.Label(input_frame, text="成本价:").grid(row=2, column=0, sticky="e")
        self.hold_cost_entry = tk.Entry(input_frame, width=15)
        self.hold_cost_entry.grid(row=2, column=1)

        tk.Label(input_frame, text="分组:").grid(row=3, column=0, sticky="e")
        self.group_var = tk.StringVar(value='组1')
        group_menu = ttk.Combobox(input_frame, textvariable=self.group_var, values=self.groups, width=12)
        group_menu.grid(row=3, column=1)

        tk.Button(input_frame, text="添加/追加", command=self.add_holding).grid(row=0, column=2, rowspan=4, padx=10)

        table_frame = tk.LabelFrame(holdings_frame, text="持仓列表", padx=10, pady=5)
        table_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        tk.Label(table_frame, text="分组过滤:").pack(side=tk.LEFT, padx=5)
        self.filter_group_var = tk.StringVar(value='所有组')
        filter_menu = ttk.Combobox(table_frame, textvariable=self.filter_group_var, values=['所有组'] + self.groups, width=12)
        filter_menu.pack(side=tk.LEFT, padx=5)
        filter_menu.bind("<<ComboboxSelected>>", lambda e: self.refresh_holdings_tree())

        tk.Button(table_frame, text="按收益排序", command=self.sort_holdings_by_profit).pack(side=tk.LEFT, padx=10)
        tk.Button(table_frame, text="编辑选中", command=self.edit_selected_holding).pack(side=tk.LEFT, padx=10)
        tk.Button(table_frame, text="删除选中", command=self.delete_selected_holding).pack(side=tk.LEFT, padx=10)

        columns = ("代码", "名称", "分组", "份额", "成本价", "当前净值", "估算净值", "估算涨跌", "总市值", "今日浮动")
        self.hold_tree = ttk.Treeview(table_frame, columns=columns, show="headings", height=15, selectmode="browse")
        for col in columns:
            self.hold_tree.heading(col, text=col)
            self.hold_tree.column(col, width=90, anchor="center")
        self.hold_tree.pack(fill=tk.BOTH, expand=True, pady=5)
        # 绑定双击事件
        self.hold_tree.bind("<Double-1>", self.on_hold_tree_double_click)

        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.hold_tree.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.hold_tree.configure(yscrollcommand=scrollbar.set)

        profit_frame = tk.Frame(holdings_frame)
        profit_frame.pack(fill=tk.X, pady=5)
        self.history_profit_label = tk.Label(profit_frame, text="历史总收益: -", font=("Arial", 11, "bold"))
        self.history_profit_label.pack(side=tk.LEFT, padx=15)
        self.today_profit_label = tk.Label(profit_frame, text="今日总浮动: -", font=("Arial", 11))
        self.today_profit_label.pack(side=tk.LEFT, padx=15)

        total_holdings_frame = tk.LabelFrame(holdings_frame, text="总持仓统计", padx=10, pady=5)
        total_holdings_frame.pack(fill=tk.X, pady=5)
        
        total_stats_frame = tk.Frame(total_holdings_frame)
        total_stats_frame.pack(fill=tk.X)
        
        self.total_shares_label = tk.Label(total_stats_frame, text="总份额: -", font=("Arial", 10))
        self.total_shares_label.pack(side=tk.LEFT, padx=20)
        
        self.total_cost_label = tk.Label(total_stats_frame, text="成本总持仓: -", font=("Arial", 10, "bold"), fg="blue")
        self.total_cost_label.pack(side=tk.LEFT, padx=20)
        
        self.total_market_label = tk.Label(total_stats_frame, text="市值总持仓: -", font=("Arial", 10, "bold"), fg="red")
        self.total_market_label.pack(side=tk.LEFT, padx=20)
        
        self.total_profit_label = tk.Label(total_stats_frame, text="总盈亏: -", font=("Arial", 10, "bold"))
        self.total_profit_label.pack(side=tk.LEFT, padx=20)

        # === Tab2: 自选基金 ===
        watch_frame = ttk.Frame(notebook)
        notebook.add(watch_frame, text="自选基金")

        watch_input_frame = tk.LabelFrame(watch_frame, text="添加自选", padx=10, pady=5)
        watch_input_frame.pack(fill=tk.X, pady=5)

        tk.Label(watch_input_frame, text="基金代码:").grid(row=0, column=0, sticky="e")
        self.watch_code_entry = tk.Entry(watch_input_frame, width=15)
        self.watch_code_entry.grid(row=0, column=1)

        tk.Button(watch_input_frame, text="添加自选", command=self.add_watch).grid(row=0, column=2, padx=10)

        watch_table_frame = tk.LabelFrame(watch_frame, text="自选列表", padx=10, pady=5)
        watch_table_frame.pack(fill=tk.BOTH, expand=True, pady=5)

        watch_columns = ("代码", "名称", "当前净值", "估算净值", "估算涨跌")
        self.watch_tree = ttk.Treeview(watch_table_frame, columns=watch_columns, show="headings", height=15)
        for col in watch_columns:
            self.watch_tree.heading(col, text=col)
            self.watch_tree.column(col, width=120, anchor="center")
        self.watch_tree.pack(fill=tk.BOTH, expand=True)
        # 绑定双击事件
        self.watch_tree.bind("<Double-1>", self.on_watch_tree_double_click)

        watch_scrollbar = ttk.Scrollbar(watch_table_frame, orient="vertical", command=self.watch_tree.yview)
        watch_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.watch_tree.configure(yscrollcommand=watch_scrollbar.set)

        # === 打印详情区 ===
        print_frame = tk.LabelFrame(self.root, text="查看基金详细信息", padx=10, pady=5)
        print_frame.pack(fill=tk.X, pady=5)

        tk.Label(print_frame, text="基金代码:").pack(side=tk.LEFT, padx=5)
        self.print_code_entry = tk.Entry(print_frame, width=15)
        self.print_code_entry.pack(side=tk.LEFT, padx=5)

        tk.Button(print_frame, text="查看详情", command=self.show_fund_details_window).pack(side=tk.LEFT, padx=5)

        # === 底部按钮和状态栏 ===
        bottom_frame = tk.Frame(self.root)
        bottom_frame.pack(fill=tk.X, pady=5)
        tk.Button(bottom_frame, text="刷新全部", command=self.refresh_all).pack(side=tk.LEFT, padx=10)
        tk.Button(bottom_frame, text="清空数据", command=self.clear_all).pack(side=tk.LEFT, padx=10)
        
        self.status_label = tk.Label(self.root, text="初始化...", relief=tk.SUNKEN, anchor=tk.W)
        self.status_label.pack(side=tk.BOTTOM, fill=tk.X)

    def load_data(self):
        self.holdings, self.watchlist, fund_cache, stock_cache = DataStorage.load()
        
        self.fetcher.cache = fund_cache
        self.fetcher.stock_cache = stock_cache
        
        # 立即显示上次保存的结果
        self.refresh_holdings_tree()
        self.refresh_watch_tree()
        
        self.status_label.config(text="已从本地缓存加载数据，正在后台刷新...")

    def save_data(self):
        DataStorage.save(
            self.holdings,
            self.watchlist,
            self.fetcher.cache,
            self.fetcher.stock_cache
        )

    def async_load_data(self):
        """异步加载数据，在后台线程中执行"""
        try:
            # 加载本地存储的数据
            self.holdings, self.watchlist, fund_cache, stock_cache = DataStorage.load()

            # 更新fetcher的缓存
            self.fetcher.cache = fund_cache
            self.fetcher.stock_cache = stock_cache

            # 标记加载完成
            self.loading_in_progress = False
        except Exception as e:
            # 加载失败，使用空数据继续
            print(f"异步加载数据失败: {e}")
            self.holdings = []
            self.watchlist = []
            self.fetcher.cache = {}
            self.fetcher.stock_cache = {}
            self.loading_in_progress = False

    def check_loading_status(self):
        """检查异步加载状态，完成后更新UI"""
        if hasattr(self, 'loading_in_progress') and self.loading_in_progress:
            # 继续等待
            self.root.after(UI_CONFIG.get('loading_delay', 100), self.check_loading_status)
        else:
            # 加载完成，更新UI
            self.after_initial_load()

    def after_initial_load(self):
        """初始加载完成后执行的通用逻辑"""
        # 刷新持仓和自选树
        self.refresh_holdings_tree()
        self.refresh_watch_tree()

        # 更新状态标签
        if hasattr(self, 'status_label') and self.status_label:
            self.status_label.config(text="数据加载完成，正在刷新实时数据...")

        # 延迟刷新实时数据，避免立即阻塞UI
        self.root.after(1000, self.refresh_all)

    def add_holding(self):
        code = self.hold_code_entry.get().strip()
        if not code:
            messagebox.showwarning("提示", "请输入基金代码")
            return
        
        code = code.zfill(6)
        
        try:
            shares = float(self.hold_shares_entry.get() or 0)
            cost = float(self.hold_cost_entry.get() or 0)
            if shares <= 0:
                raise ValueError
        except:
            messagebox.showwarning("提示", "份额和成本价请输入有效正数")
            return

        group = self.group_var.get()
        name = self.fetcher.get_fund_name(code)
        
        new_holding = {
            'code': code, 'name': name, 'shares': shares, 'cost': cost, 'group': group,
            'last_nav': None, 'latest_nav': None, 'est_nav': None, 'est_pct': "-",
            'history_profit': "-", 'today_profit': "-", 'market_value': "-"
        }

        for h in self.holdings:
            if h['code'] == code and h['group'] == group:
                old_total = h['shares'] * h['cost']
                h['shares'] += shares
                h['cost'] = (old_total + cost * shares) / h['shares'] if h['shares'] > 0 else cost
                self.refresh_holdings(force=True)
                self.refresh_holdings_tree()
                self.save_data()
                messagebox.showinfo("成功", f"已追加并更新 {code} ({group})")
                return
        
        self.holdings.append(new_holding)
        self.refresh_holdings(force=True)
        self.refresh_holdings_tree()
        self.save_data()
        messagebox.showinfo("成功", f"已添加 {code} ({group})")

    def on_hold_tree_double_click(self, _event):
        """持仓列表双击事件处理"""
        selected = self.hold_tree.selection()
        if not selected:
            return
        item = self.hold_tree.item(selected[0])
        values = item['values']
        if not values:
            return
        code = str(values[0]).zfill(6)
        self.show_fund_details_window(code)

    def on_watch_tree_double_click(self, _event):
        """自选列表双击事件处理"""
        selected = self.watch_tree.selection()
        if not selected:
            return
        item = self.watch_tree.item(selected[0])
        values = item['values']
        if not values:
            return
        code = str(values[0]).zfill(6)
        self.show_fund_details_window(code)

    def edit_selected_holding(self):
        selected = self.hold_tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选中一行持仓")
            return

        item = self.hold_tree.item(selected[0])
        values = item['values']
        code = str(values[0]).zfill(6)
        group = str(values[2])
        
        new_shares = simpledialog.askfloat("编辑", f"修改 {code} 份额（当前: {values[3]}）:", initialvalue=float(values[3]))
        if new_shares is None or new_shares <= 0: return

        new_cost = simpledialog.askfloat("编辑", f"修改 {code} 成本（当前: {values[4]}）:", initialvalue=float(values[4]))
        if new_cost is None: return

        for h in self.holdings:
            if h['code'] == code and h['group'] == group:
                h['shares'] = new_shares
                h['cost'] = new_cost
                break

        self.refresh_holdings(force=True)
        self.refresh_holdings_tree()
        self.save_data()
        messagebox.showinfo("成功", f"{code} 已更新")

    def delete_selected_holding(self):
        selected = self.hold_tree.selection()
        if not selected:
            messagebox.showwarning("提示", "请先选中一行持仓")
            return

        item = self.hold_tree.item(selected[0])
        code = str(item['values'][0]).zfill(6)
        group = str(item['values'][2])

        if not messagebox.askyesno("确认", f"确定删除 {code} ({group}) 吗？"):
            return

        self.holdings = [h for h in self.holdings if not (str(h['code']).zfill(6) == code and str(h['group']) == group)]
        
        self.save_data()
        self.refresh_holdings_tree()
        messagebox.showinfo("成功", f"已删除 {code}")

    def add_watch(self):
        code = self.watch_code_entry.get().strip()
        if not code:
            messagebox.showwarning("提示", "请输入基金代码")
            return
        code = code.zfill(6)
        
        if any(w['code'] == code for w in self.watchlist):
            messagebox.showwarning("提示", "该基金已在自选列表中")
            return
        name = self.fetcher.get_fund_name(code)
        self.watchlist.append({'code': code, 'name': name, 'latest_nav': None, 'est_nav': None, 'est_pct': "-"})
        self.refresh_watchlist(force=True)
        self.refresh_watch_tree()
        self.save_data()

    def refresh_all(self):
        # 如果异步加载仍在进行中，延迟执行
        if hasattr(self, 'loading_in_progress') and self.loading_in_progress:
            self.root.after(500, self.refresh_all)
            return

        self.status_label.config(text="正在刷新数据...")
        self.root.update()
        self.refresh_holdings(force=False)
        self.refresh_watchlist(force=False)
        self.refresh_holdings_tree()
        self.refresh_watch_tree()
        self.status_label.config(text=f"最后更新: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    def refresh_holdings(self, force=False):
        now = time.time()
        total_history_profit = 0.0
        total_today_profit = 0.0
        total_cost_value = 0.0
        total_market_value = 0.0

        for h in self.holdings:
            code = h['code']
            
            use_cache = False
            if not force and code in self.fetcher.cache:
                if now - self.fetcher.cache[code].get('timestamp', 0) < 1800:  # 30分钟
                    use_cache = True
            
            if not use_cache:
                last_nav, latest_nav, final_nav, pct = self.fetcher.estimate_fund(code)
                if code not in self.fetcher.cache: self.fetcher.cache[code] = {}
                self.fetcher.cache[code]['timestamp'] = now
                self.fetcher.cache[code]['last_nav'] = last_nav
                self.fetcher.cache[code]['latest_nav'] = latest_nav
                self.fetcher.cache[code]['final_nav'] = final_nav
                self.fetcher.cache[code]['pct'] = pct
            else:
                last_nav = self.fetcher.cache[code].get('last_nav')
                latest_nav = self.fetcher.cache[code].get('latest_nav')
                final_nav = self.fetcher.cache[code].get('final_nav')
                pct = self.fetcher.cache[code].get('pct', 0.0)
            
            h['last_nav'] = last_nav
            h['latest_nav'] = latest_nav
            h['est_nav'] = final_nav
            h['est_pct'] = f"{pct:+.2f}%" if final_nav is not None else "-"
            
            if isinstance(h['est_nav'], (int, float)) and h['cost'] > 0:
                history_profit = h['shares'] * (h['est_nav'] - h['cost'])
                h['history_profit'] = f"{history_profit:+.2f}"
                
                if isinstance(h['latest_nav'], (int, float)):
                    today_change = h['est_nav'] - h['latest_nav']
                    today_profit = h['shares'] * today_change
                    h['today_profit'] = f"{today_profit:+.2f}"
                else:
                    h['today_profit'] = "-"

                h['market_value'] = f"{h['shares'] * h['est_nav']:.2f}"

                total_cost_value += h['shares'] * h['cost']
                total_market_value += h['shares'] * h['est_nav']
                
                if h['history_profit'] != "-": total_history_profit += float(h['history_profit'])
                if h['today_profit'] != "-": total_today_profit += float(h['today_profit'])
            else:
                h['history_profit'] = "-"
                h['today_profit'] = "-"
                h['market_value'] = "-"
        
        self.history_profit_label.config(text=f"历史总收益: {total_history_profit:+.2f}")
        self.today_profit_label.config(text=f"今日总浮动: {total_today_profit:+.2f}")
        
        total_shares = sum(h['shares'] for h in self.holdings if isinstance(h['shares'], (int, float)))
        self.total_shares_label.config(text=f"总份额: {total_shares:.2f} 份")
        self.total_cost_label.config(text=f"成本总持仓: ¥{total_cost_value:,.2f}")
        self.total_market_label.config(text=f"市值总持仓: ¥{total_market_value:,.2f}")
        
        total_profit = total_market_value - total_cost_value
        total_profit_pct = (total_profit / total_cost_value * 100) if total_cost_value > 0 else 0
        profit_color = "green" if total_profit >= 0 else "red"
        self.total_profit_label.config(text=f"总盈亏: {total_profit:+.2f} ({total_profit_pct:+.2f}%)", fg=profit_color)

    def refresh_watchlist(self, force=False):
        now = time.time()
        for w in self.watchlist:
            code = w['code']
            use_cache = False
            if not force and code in self.fetcher.cache:
                if now - self.fetcher.cache[code].get('timestamp', 0) < 1800:  # 30分钟
                    use_cache = True
            
            if not use_cache:
                _, latest_nav, est_nav, est_pct = self.fetcher.estimate_fund(code)
                if code not in self.fetcher.cache: self.fetcher.cache[code] = {}
                self.fetcher.cache[code]['timestamp'] = now
                self.fetcher.cache[code]['latest_nav'] = latest_nav
                self.fetcher.cache[code]['est_nav'] = est_nav
                self.fetcher.cache[code]['est_pct'] = est_pct
            else:
                latest_nav = self.fetcher.cache[code].get('latest_nav')
                est_nav = self.fetcher.cache[code].get('est_nav')
                est_pct = self.fetcher.cache[code].get('est_pct', 0.0)
            
            if not self.fetcher.is_trading_time() and latest_nav is not None:
                est_nav = latest_nav
                est_pct = 0.0
            
            w['latest_nav'] = latest_nav if latest_nav is not None else "-"
            w['est_nav'] = est_nav if est_nav is not None else "-"
            w['est_pct'] = f"{est_pct:+.2f}%" if est_nav is not None else "-"

    def _format_holding_values(self, holding):
        """格式化持仓数据为Treeview值"""
        return (
            holding['code'],
            holding['name'],
            holding['group'],
            f"{holding['shares']:.2f}",
            f"{holding['cost']:.4f}" if holding['cost'] > 0 else "-",
            f"{holding['latest_nav']:.4f}" if isinstance(holding['latest_nav'], (int, float)) else holding['latest_nav'],
            f"{holding['est_nav']:.4f}" if isinstance(holding['est_nav'], (int, float)) else holding['est_nav'],
            holding['est_pct'],
            holding['market_value'],
            holding['today_profit']
        )

    def refresh_holdings_tree(self):
        """刷新持仓树，支持增量更新"""
        if not ENABLE_INCREMENTAL_UPDATE:
            # 原有完全重建逻辑
            for item in self.hold_tree.get_children():
                self.hold_tree.delete(item)

            filter_group = self.filter_group_var.get()
            filtered = [h for h in self.holdings if filter_group == '所有组' or h['group'] == filter_group]

            for h in filtered:
                self.hold_tree.insert("", "end", values=self._format_holding_values(h))
            return

        # 增量更新逻辑
        # 1. 获取当前显示的项
        current_items = {}
        for item in self.hold_tree.get_children():
            values = self.hold_tree.item(item)['values']
            if values and len(values) > 0:
                code = str(values[0]).zfill(6)
                current_items[code] = (item, values)

        # 2. 过滤要显示的数据
        filter_group = self.filter_group_var.get()
        filtered = [h for h in self.holdings if filter_group == '所有组' or h['group'] == filter_group]

        # 3. 更新或添加项
        for h in filtered:
            code = h['code']
            new_values = self._format_holding_values(h)

            if code in current_items:
                item_id, old_values = current_items[code]
                if old_values != new_values:
                    self.hold_tree.item(item_id, values=new_values)
                del current_items[code]  # 标记为已处理
            else:
                # 新项
                self.hold_tree.insert("", "end", values=new_values)

        # 4. 删除不再显示的项
        for item_id, _ in current_items.values():
            self.hold_tree.delete(item_id)

    def _format_watchlist_values(self, watch_item):
        """格式化自选基金数据为Treeview值"""
        return (
            watch_item['code'],
            watch_item['name'],
            f"{watch_item['latest_nav']:.4f}" if isinstance(watch_item['latest_nav'], (int, float)) else watch_item['latest_nav'],
            f"{watch_item['est_nav']:.4f}" if isinstance(watch_item['est_nav'], (int, float)) else watch_item['est_nav'],
            watch_item['est_pct']
        )

    def refresh_watch_tree(self):
        """刷新自选树，支持增量更新"""
        if not ENABLE_INCREMENTAL_UPDATE:
            # 原有完全重建逻辑
            for item in self.watch_tree.get_children():
                self.watch_tree.delete(item)
            for w in self.watchlist:
                self.watch_tree.insert("", "end", values=self._format_watchlist_values(w))
            return

        # 增量更新逻辑
        # 1. 获取当前显示的项
        current_items = {}
        for item in self.watch_tree.get_children():
            values = self.watch_tree.item(item)['values']
            if values and len(values) > 0:
                code = str(values[0]).zfill(6)
                current_items[code] = (item, values)

        # 2. 更新或添加项
        for w in self.watchlist:
            code = w['code']
            new_values = self._format_watchlist_values(w)

            if code in current_items:
                item_id, old_values = current_items[code]
                if old_values != new_values:
                    self.watch_tree.item(item_id, values=new_values)
                del current_items[code]  # 标记为已处理
            else:
                # 新项
                self.watch_tree.insert("", "end", values=new_values)

        # 3. 删除不再显示的项
        for item_id, _ in current_items.values():
            self.watch_tree.delete(item_id)

    def sort_holdings_by_profit(self):
        self.holdings.sort(key=lambda h: float(h['history_profit']) if h['history_profit'] != "-" else float('-inf'), reverse=True)
        self.refresh_holdings_tree()

    def show_fund_details_window(self, code=None):
        if code is None:
            code = self.print_code_entry.get().strip()
        if not code:
            messagebox.showwarning("提示", "请输入基金代码")
            return

        code = code.zfill(6)
        name = self.fetcher.get_fund_name(code)
        last_nav, latest_nav, est_nav, est_pct = self.fetcher.estimate_fund(code)
        holdings_df, report_date = self.fetcher.get_fund_holdings(code)

        # 创建详情窗口
        detail_win = tk.Toplevel(self.root)
        detail_win.title(f"基金详情 - {code} {name}")
        detail_win.geometry("780x620")
        detail_win.resizable(True, True)

        text = scrolledtext.ScrolledText(detail_win, wrap=tk.WORD, font=("Consolas", 10), padx=10, pady=10)
        text.pack(fill=tk.BOTH, expand=True)

        def append(s):
            text.insert(tk.END, s + "\n")
            text.see(tk.END)

        append("=" * 70)
        append(f"基金详情: {code} - {name}")
        append("=" * 70)

        if latest_nav is not None:
            last_nav_str = f"{last_nav:.4f}" if last_nav is not None else "N/A"
            if last_nav is not None and last_nav != 0:
                nav_change_pct = ((latest_nav - last_nav) / last_nav) * 100
                nav_change_str = f"({nav_change_pct:+.2f}%)"
            else:
                nav_change_str = ""
            append(f"[净值] 当前净值({latest_nav:.4f}), 上日净值({last_nav_str}) {nav_change_str}")
        else:
            append("[净值] 获取失败")

        if est_nav is not None:
            append(f"[估算] 估算净值({est_nav:.4f}), 估算涨跌({est_pct:+.2f}%)")

        append("")

        if not holdings_df.empty:
            append(f"[持仓详情] (数据报告期: {report_date}) 前十大重仓股:")
            append(f"{'股票代码':<10} {'股票名称':<20} {'占净值比例':>10}")
            append("-" * 80)
            for _, row in holdings_df.iterrows():
                append(f"{row['股票代码']:<10} {row['股票名称']:<20} {row['占净值比例']*100:>9.2f}%")
            
            total_weight = holdings_df['占净值比例'].sum()
            append(f"前十大总权重: {total_weight*100:.2f}%")
            append("-" * 80)

            append("\n[个股实时涨跌]:")
            for _, row in holdings_df.iterrows():
                ch, _ = self.fetcher.get_stock_realtime_change(row['股票代码'], row.get('股票名称', ''))
                stock_name = row.get('股票名称', '未知名称')
                append(f"  {row['股票代码']}  {stock_name:<20} : {ch*100:+.2f}%")
        else:
            append(f"[持仓] 无数据或抓取失败 ({report_date})")

        append("\n" + "=" * 70)
        append("[持仓总览]")
        append("=" * 70)

        holding_exists = any(h['code'] == code for h in self.holdings)
        
        if holding_exists:
            total_shares = total_cost = total_market = total_profit = 0.0
            
            for h in self.holdings:
                if h['code'] == code:
                    if isinstance(h['shares'], (int, float)) and isinstance(h['cost'], (int, float)):
                        market_val = float(h['market_value']) if h['market_value'] not in ["-", None] else (h['shares'] * h['est_nav'] if isinstance(h['est_nav'], (int, float)) else 0)
                        cost_val = h['shares'] * h['cost']
                        profit = market_val - cost_val
                        
                        total_shares += h['shares']
                        total_cost += cost_val
                        total_market += market_val
                        total_profit += profit
            
            append(f"总份额: {total_shares:.2f} 份")
            append(f"成本总持仓: ¥{total_cost:,.2f}")
            append(f"市值总持仓: ¥{total_market:,.2f}")
            if total_cost > 0:
                append(f"总盈亏: {total_profit:+.2f}  ({total_profit/total_cost*100:+.2f}%)")
            else:
                append("总盈亏: —")
        else:
            append("该基金不在您的持仓列表中")

        append("=" * 70)

        text.config(state=tk.DISABLED)  # 只读

    def auto_refresh(self):
        while self.running:
            try:
                now = datetime.now()
                is_trading_day = now.weekday() < 5 
                is_trading_hours = (9 <= now.hour < 15) or (now.hour == 15 and now.minute <= 30)

                if is_trading_day and is_trading_hours:
                    self.refresh_all()
                elif is_trading_day and not is_trading_hours:
                    self.refresh_all() 
                    next_day = now.replace(hour=9, minute=0, second=0, microsecond=0)
                    if now.hour >= 15:
                        next_day += timedelta(days=1)
                    sleep_sec = (next_day - now).total_seconds()
                    if sleep_sec > 0:
                        time.sleep(sleep_sec)
                    continue
                time.sleep(60)
            except:
                time.sleep(60)

    def clear_all(self):
        if messagebox.askyesno("确认", "清空所有持仓和自选数据？"):
            self.holdings = []
            self.watchlist = []
            self.fetcher.cache = {}
            self.fetcher.stock_cache = {}
            self.refresh_holdings_tree()
            self.refresh_watch_tree()
            self.save_data()
            self.status_label.config(text="数据已清空")

    def on_closing(self):
        self.running = False
        self.save_data()
        self.root.destroy()


if __name__ == "__main__":
    # 仅用于测试独立运行（正常情况下由 main.py 启动）
    root = tk.Tk()
    app = FundEstimatorApp(root)
    root.mainloop()