# Python 线程池示例
from concurrent.futures import ThreadPoolExecutor

def task(i):
    print(f"任务 {i} 运行")

with ThreadPoolExecutor(3) as e:
    for i in range(5):
        e.submit(task, i)
