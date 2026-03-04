import csv
import time
import random
from typing import List, Dict
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

# 配置路径
INPUT_CSV = r"d:\11study\Xianyu\贵州旅游可视化\爬虫\高德地图\output\guizhou_a_scenic_all.csv"
OUTPUT_CSV = r"d:\11study\Xianyu\贵州旅游可视化\爬虫\ctrip_scenic_urls.csv"
CTRIP_HOME_URL = "https://www.ctrip.com/?allianceid=4902&sid=22921635&msclkid=5d18c9b5d6051e9ef407a0287c438b43&keywordid=82533150989442"

def init_driver(headless: bool = False) -> webdriver.Chrome:
    """初始化 Selenium Chrome 浏览器"""
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    
    # 设置 User-Agent 和反爬配置
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    prefs = {"credentials_enable_service": False, "profile.password_manager_enabled": False}
    options.add_experimental_option("prefs", prefs)

    service = Service()
    driver = webdriver.Chrome(service=service, options=options)
    
    # 隐藏 webdriver 特征
    driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
        "source": """
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """
    })
    
    driver.set_page_load_timeout(30)
    return driver

def random_wait(min_sec: float = 2.0, max_sec: float = 4.0):
    time.sleep(random.uniform(min_sec, max_sec))

def get_scenic_names(csv_path: str) -> List[str]:
    """从 CSV 读取景区名称"""
    names = []
    try:
        with open(csv_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                if row.get('name'):
                    names.append(row['name'])
    except Exception as e:
        print(f"读取 CSV 失败: {e}")
    return names

def search_scenic_url(driver, wait, scenic_name: str) -> str:
    """
    在携程首页搜索景区名，点击搜索后，获取跳转后的新页面 URL。
    注意：携程搜索后通常会跳转到搜索结果列表页或直接跳转到匹配的详情页。
    本脚本目标是获取搜索后的着陆页 URL。
    """
    try:
        # 1. 访问首页
        driver.get(CTRIP_HOME_URL)
        # 等待输入框加载
        input_box = wait.until(EC.presence_of_element_located((By.ID, "_allSearchKeyword")))
        
        # 2. 清空并输入景区名
        input_box.clear()
        input_box.send_keys(scenic_name)
        random_wait(0.5, 1.0)
        
        # 3. 点击搜索按钮
        # 尝试定位搜索按钮
        search_btn = driver.find_element(By.ID, "search_button_global")
        search_btn.click()
        
        # 4. 等待跳转
        # 搜索点击后通常会打开新标签页，或者在当前页跳转
        # 我们需要处理窗口句柄
        
        original_window = driver.current_window_handle
        # 等待新窗口出现（如果有）
        try:
            wait.until(EC.number_of_windows_to_be(2))
            # 切换到新窗口
            for window_handle in driver.window_handles:
                if window_handle != original_window:
                    driver.switch_to.window(window_handle)
                    break
        except TimeoutException:
            # 如果没有新窗口，说明是在当前页跳转，继续
            pass
            
        # 等待页面加载完成（通过检查 URL 变化或特定元素）
        # 这里简单等待几秒，让 URL 稳定
        random_wait(2.0, 4.0)
        
        current_url = driver.current_url
        print(f"[成功] {scenic_name} -> {current_url}")
        
        # 如果打开了新窗口，获取完 URL 后关闭它并切回主窗口，准备下一次搜索
        if len(driver.window_handles) > 1:
            driver.close()
            driver.switch_to.window(original_window)
            
        return current_url

    except Exception as e:
        print(f"[失败] 搜索 {scenic_name} 时出错: {e}")
        # 确保出错也能切回主窗口（如果有多个窗口）
        if len(driver.window_handles) > 1:
            driver.close()
            driver.switch_to.window(driver.window_handles[0])
        return ""

def main():
    # 1. 读取景区名
    scenic_names = get_scenic_names(INPUT_CSV)
    print(f"共读取到 {len(scenic_names)} 个景区。")
    if not scenic_names:
        return

    # 2. 初始化浏览器
    driver = init_driver(headless=False) # 建议先用有头模式观察
    wait = WebDriverWait(driver, 15)
    
    results = []

    try:
        # 3. 遍历搜索
        # 为了演示，先只取前 5 个，确认无误后可去掉切片 [0:5]
        # for name in scenic_names[0:5]: 
        for name in scenic_names:
            url = search_scenic_url(driver, wait, name)
            results.append({"name": name, "ctrip_url": url})
            # 随机等待，防止请求过快
            random_wait(1.0, 3.0)
            
    finally:
        driver.quit()

    # 4. 保存结果
    if results:
        with open(OUTPUT_CSV, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=["name", "ctrip_url"])
            writer.writeheader()
            writer.writerows(results)
        print(f"结果已保存至: {OUTPUT_CSV}")

if __name__ == "__main__":
    main()
