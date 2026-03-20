"""
启动性能测试
测量应用启动时间
"""

import sys
import time
import threading

# 添加当前目录到路径
sys.path.insert(0, '.')

def test_import_performance():
    """测试导入性能"""
    print("测试模块导入性能...")

    import_times = {}

    # 测试各个模块的导入时间
    modules_to_test = [
        ('config', '配置模块'),
        ('fetcher', '数据获取模块'),
        ('storage', '数据存储模块'),
        ('data_manager', '数据管理模块'),
    ]

    for module_name, description in modules_to_test:
        try:
            start_time = time.perf_counter()
            __import__(module_name)
            end_time = time.perf_counter()
            import_time = (end_time - start_time) * 1000  # 毫秒
            import_times[module_name] = import_time
            print(f"  {description}: {import_time:.2f} ms")
        except ImportError as e:
            print(f"  {description}: 导入失败 - {e}")
            import_times[module_name] = None

    return import_times

def test_app_initialization():
    """测试应用初始化性能（不显示GUI）"""
    print("\n测试应用初始化性能（不创建Tk窗口）...")

    try:
        # 导入app模块但不创建Tk窗口
        start_time = time.perf_counter()

        import tkinter as tk
        from app import FundEstimatorApp

        # 模拟创建根窗口但不进入主循环
        root = tk.Tk()
        root.withdraw()  # 隐藏窗口

        # 创建应用实例
        app = FundEstimatorApp(root)

        end_time = time.perf_counter()
        init_time = (end_time - start_time) * 1000  # 毫秒

        print(f"  应用初始化时间: {init_time:.2f} ms")

        # 获取一些状态信息
        print(f"  持仓数量: {len(app.holdings)}")
        print(f"  自选数量: {len(app.watchlist)}")
        print(f"  异步加载启用: {hasattr(app, 'loading_in_progress')}")

        # 清理
        root.destroy()

        return init_time

    except Exception as e:
        print(f"  应用初始化失败: {e}")
        import traceback
        traceback.print_exc()
        return None

def test_thread_safety():
    """测试线程安全性"""
    print("\n测试线程安全性...")

    try:
        from fetcher import FundFetcher

        fetcher = FundFetcher()
        results = []
        errors = []

        def worker(worker_id):
            """工作线程函数"""
            try:
                # 模拟并发访问
                test_codes = ['000001', '000002', '000858']
                for code in test_codes:
                    # 测试获取基金名称
                    name = fetcher.get_fund_name(code)
                    # 测试批量获取股票数据
                    if hasattr(fetcher, 'batch_get_stock_changes'):
                        changes = fetcher.batch_get_stock_changes([code])

                results.append(worker_id)
            except Exception as e:
                errors.append((worker_id, str(e)))

        # 创建多个线程
        threads = []
        for i in range(5):
            t = threading.Thread(target=worker, args=(i,))
            threads.append(t)

        # 启动所有线程
        for t in threads:
            t.start()

        # 等待所有线程完成
        for t in threads:
            t.join()

        print(f"  工作线程完成: {len(results)}/{len(threads)}")
        if errors:
            print(f"  错误数量: {len(errors)}")
            for worker_id, error in errors[:3]:  # 只显示前3个错误
                print(f"    线程{worker_id}: {error}")
        else:
            print("  所有线程执行成功")

        return len(errors) == 0

    except Exception as e:
        print(f"  线程测试失败: {e}")
        return False

def main():
    """主测试函数"""
    print("="*60)
    print("基金预估工具启动性能测试")
    print("="*60)

    # 测试1: 导入性能
    import_times = test_import_performance()

    # 测试2: 应用初始化
    init_time = test_app_initialization()

    # 测试3: 线程安全
    thread_safe = test_thread_safety()

    # 生成报告
    print("\n" + "="*60)
    print("启动性能测试总结")
    print("="*60)

    # 计算总导入时间
    valid_times = [t for t in import_times.values() if t is not None]
    if valid_times:
        total_import_time = sum(valid_times)
        print(f"模块导入总时间: {total_import_time:.2f} ms")

    if init_time:
        print(f"应用初始化时间: {init_time:.2f} ms")

        # 评估启动性能
        if init_time < 2000:
            print("启动性能: 优秀 (< 2秒)")
        elif init_time < 5000:
            print("启动性能: 良好 (2-5秒)")
        else:
            print("启动性能: 需要优化 (> 5秒)")

    print(f"线程安全性: {'通过' if thread_safe else '失败'}")

    print("\n优化检查:")
    print(f"  1. 异步数据加载: {'已启用' if hasattr(sys.modules.get('config', {}), 'ENABLE_ASYNC_LOADING') else '未配置'}")
    print(f"  2. 并发股票获取: {'已启用' if hasattr(sys.modules.get('config', {}), 'ENABLE_CONCURRENT_FETCH') else '未配置'}")
    print(f"  3. 增量UI更新: {'已启用' if hasattr(sys.modules.get('config', {}), 'ENABLE_INCREMENTAL_UPDATE') else '未配置'}")

    print("\n[OK] 启动性能测试完成")

    return 0

if __name__ == "__main__":
    sys.exit(main())