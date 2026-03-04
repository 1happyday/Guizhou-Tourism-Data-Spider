import csv
import time
import random
from typing import List, Dict
from ctrip_comments_spider import run_spider

# 配置路径
INPUT_URLS_CSV = r"d:\11study\Xianyu\贵州旅游可视化\爬虫\ctrip_scenic_urls.csv"

def get_scenic_urls(csv_path: str) -> List[Dict]:
    """从 CSV 读取景区名称和 URL"""
    scenics = []
    try:
        with open(csv_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get('name') and row.get('ctrip_url'):
                    scenics.append({
                        "name": row['name'],
                        "url": row['ctrip_url']
                    })
    except Exception as e:
        print(f"读取 CSV 失败: {e}")
    return scenics

def main():
    # 1. 读取待爬取的景区列表
    scenics = get_scenic_urls(INPUT_URLS_CSV)
    print(f"共读取到 {len(scenics)} 个待爬取景区。")
    
    if not scenics:
        print("没有可爬取的任务。")
        return

    # 2. 遍历爬取
    for i, scenic in enumerate(scenics):
        name = scenic["name"]
        url = scenic["url"]
        
        print(f"\n[{i+1}/{len(scenics)}] 开始爬取: {name}")
        print(f"URL: {url}")
        
        try:
            # 调用 ctrip_comments_spider.py 中的核心函数
            run_spider(name, url)
            print(f"[{name}] 爬取完成。")
        except Exception as e:
            print(f"[{name}] 爬取过程中发生异常: {e}")
        
        # 3. 随机等待，防止请求过快被封 IP
        wait_time = random.uniform(5.0, 10.0)
        print(f"等待 {wait_time:.1f} 秒后继续下一个...")
        time.sleep(wait_time)

    print("\n所有任务执行完毕！")

if __name__ == "__main__":
    main()
