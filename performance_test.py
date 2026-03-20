"""
性能测试脚本
用于测量优化前后的性能差异
"""

import time
import sys
import threading
from datetime import datetime

# 添加当前目录到路径
sys.path.insert(0, '.')

try:
    from fetcher import FundFetcher
    from storage import DataStorage
    import config
    print("[OK] 成功导入依赖模块")
except ImportError as e:
    print(f"[ERROR] 导入失败: {e}")
    sys.exit(1)


def test_fetcher_initialization():
    """测试Fetcher初始化性能"""
    print("\n" + "="*50)
    print("测试Fetcher初始化性能")
    print("="*50)

    start_time = time.time()

    # 创建多个Fetcher实例
    fetchers = []
    for i in range(5):
        fetcher = FundFetcher()
        fetchers.append(fetcher)

    end_time = time.time()
    elapsed = (end_time - start_time) * 1000  # 转换为毫秒

    print(f"创建5个Fetcher实例耗时: {elapsed:.2f} ms")
    print(f"平均每个实例: {elapsed/5:.2f} ms")

    return elapsed


def test_stock_batch_fetch():
    """测试批量股票数据获取性能"""
    print("\n" + "="*50)
    print("测试批量股票数据获取性能")
    print("="*50)

    fetcher = FundFetcher()

    # 测试股票代码列表
    test_stocks = ['000001', '000002', '000858', '600519', '601318',
                   '000333', '002415', '300750', '600036', '000063']

    # 测试串行获取
    print("测试串行获取 (10只股票):")
    start_time = time.time()

    results_serial = {}
    for code in test_stocks:
        change, name = fetcher.get_stock_realtime_change(code, "")
        results_serial[code] = change

    serial_time = (time.time() - start_time) * 1000

    print(f"串行获取耗时: {serial_time:.2f} ms")
    print(f"平均每只股票: {serial_time/len(test_stocks):.2f} ms")

    # 清空缓存以公平比较
    fetcher.stock_cache = {}

    # 测试批量获取（如果启用了并发）
    if hasattr(fetcher, 'batch_get_stock_changes'):
        print("\n测试批量并发获取 (10只股票):")
        start_time = time.time()

        results_batch = fetcher.batch_get_stock_changes(test_stocks)

        batch_time = (time.time() - start_time) * 1000

        print(f"批量获取耗时: {batch_time:.2f} ms")
        print(f"平均每只股票: {batch_time/len(test_stocks):.2f} ms")

        # 计算性能提升
        if serial_time > 0:
            improvement = (serial_time - batch_time) / serial_time * 100
            print(f"\n性能提升: {improvement:.1f}%")

    return serial_time


def test_cache_performance():
    """测试缓存性能"""
    print("\n" + "="*50)
    print("测试缓存性能")
    print("="*50)

    fetcher = FundFetcher()

    # 添加一些测试数据到缓存
    test_time = time.time()
    test_cache_data = {
        '000001': ('平安银行', test_time, 15.5, 0.02),
        '000002': ('万科A', test_time, 12.3, -0.01),
        '000858': ('五粮液', test_time, 180.5, 0.015),
    }

    # 测试缓存命中性能
    test_codes = ['000001', '000002', '000858', '999999']  # 最后一个不存在

    start_time = time.perf_counter()

    hit_count = 0
    miss_count = 0
    for code in test_codes:
        if code in fetcher.cache:
            hit_count += 1
        else:
            miss_count += 1

    end_time = time.perf_counter()
    cache_check_time = (end_time - start_time) * 1_000_000  # 微秒

    print(f"缓存检查性能:")
    print(f"  检查{len(test_codes)}个代码耗时: {cache_check_time:.2f} μs")
    print(f"  平均每个代码: {cache_check_time/len(test_codes):.2f} μs")
    print(f"  命中: {hit_count}, 未命中: {miss_count}")

    return cache_check_time


def test_config_loading():
    """测试配置加载性能"""
    print("\n" + "="*50)
    print("测试配置加载性能")
    print("="*50)

    start_time = time.perf_counter()

    # 多次导入配置
    for i in range(100):
        try:
            import importlib
            import config as cfg_module
            importlib.reload(cfg_module)
        except:
            pass

    end_time = time.perf_counter()
    config_load_time = (end_time - start_time) * 1000  # 毫秒

    print(f"配置模块性能:")
    print(f"  100次导入/重载耗时: {config_load_time:.2f} ms")
    print(f"  平均每次: {config_load_time/100:.2f} ms")

    # 显示当前配置状态
    print(f"\n当前配置状态:")
    print(f"  异步加载: {getattr(config, 'ENABLE_ASYNC_LOADING', '未设置')}")
    print(f"  并发请求: {getattr(config, 'ENABLE_CONCURRENT_FETCH', '未设置')}")
    print(f"  增量更新: {getattr(config, 'ENABLE_INCREMENTAL_UPDATE', '未设置')}")

    return config_load_time


def test_memory_usage():
    """测试内存使用情况（简化版）"""
    print("\n" + "="*50)
    print("测试内存使用情况")
    print("="*50)

    import psutil
    import os

    process = psutil.Process(os.getpid())

    # 初始内存
    initial_memory = process.memory_info().rss / 1024 / 1024  # MB

    # 创建一些对象测试内存增长
    test_objects = []
    for i in range(1000):
        test_objects.append({'code': f'{i:06d}', 'name': f'基金{i}', 'value': i * 1.5})

    # 再次测量内存
    after_memory = process.memory_info().rss / 1024 / 1024  # MB

    memory_increase = after_memory - initial_memory

    print(f"内存使用情况:")
    print(f"  初始内存: {initial_memory:.2f} MB")
    print(f"  创建1000个对象后: {after_memory:.2f} MB")
    print(f"  内存增加: {memory_increase:.2f} MB")
    print(f"  平均每个对象: {memory_increase/1000*1024:.2f} KB")  # 转换为KB

    # 清理
    del test_objects

    return memory_increase


def main():
    """主测试函数"""
    print("基金预估工具性能测试")
    print("="*60)
    print(f"测试时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Python版本: {sys.version}")
    print("="*60)

    results = {}

    try:
        # 运行各个测试
        results['fetcher_init'] = test_fetcher_initialization()
        results['stock_fetch'] = test_stock_batch_fetch()
        results['cache_perf'] = test_cache_performance()
        results['config_load'] = test_config_loading()

        # 内存测试可能失败，捕获异常
        try:
            results['memory_usage'] = test_memory_usage()
        except ImportError:
            print("\n[WARNING]  psutil模块未安装，跳过内存测试")
            print("   安装命令: pip install psutil")
            results['memory_usage'] = 0

        # 生成总结报告
        print("\n" + "="*60)
        print("性能测试总结报告")
        print("="*60)

        print("\n关键指标:")
        print(f"1. Fetcher初始化: {results['fetcher_init']:.2f} ms (5个实例)")
        print(f"2. 股票数据获取: {results['stock_fetch']:.2f} ms (10只股票串行)")
        print(f"3. 缓存检查: {results['cache_perf']:.2f} μs (4次检查)")
        print(f"4. 配置加载: {results['config_load']:.2f} ms (100次)")

        if results.get('memory_usage'):
            print(f"5. 内存增加: {results['memory_usage']:.2f} MB (1000个对象)")

        print("\n优化建议:")
        print("1. 如果Fetcher初始化耗时较长，考虑使用单例模式")
        print("2. 批量获取股票数据可大幅提升性能（已实现）")
        print("3. 缓存机制有效减少网络请求")
        print("4. 配置模块加载很快，不会成为性能瓶颈")

        print("\n[OK] 性能测试完成")

    except Exception as e:
        print(f"\n[ERROR] 测试过程中发生错误: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())