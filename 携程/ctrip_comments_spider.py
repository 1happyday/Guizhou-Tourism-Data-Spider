# -*- coding: utf-8 -*-
"""
功能：使用 Selenium 自动化浏览器，抓取携程网某个贵州景点的用户评论数据
     （示例：黄果树瀑布），仅抓取前 2 页评论，用于论文案例分析。

环境依赖（命令行安装）：
    pip install selenium

还需要安装对应浏览器驱动（以 Chrome 为例）：
    1. 查看自己 Chrome 版本（浏览器设置中查看）
    2. 去 https://chromedriver.chromium.org 下载匹配版本的 chromedriver
    3. 将 chromedriver.exe 放到：
        - 与本脚本同一目录，或
        - 已经加入系统 PATH 的目录

注意：
    本脚本仅作学习 / 研究使用，请勿用于高频、大规模爬取。
"""

import csv
import random
import re
import time
from typing import List, Dict, Optional

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.common.exceptions import (
    TimeoutException,
    NoSuchElementException,
    WebDriverException,
)
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


# TODO: 请将此 URL 替换为你要爬取的具体景点页面链接
# 示例（请手动在浏览器打开 you.ctrip.com，搜索“黄果树瀑布”，复制景点详情页 URL）：
TARGET_URL = "https://you.ctrip.com/sight/anshun518/17678.html?renderPlatform="


# 只爬取前 2 页，避免过多请求
MAX_PAGES = 2

# 输出 CSV 文件名
OUTPUT_COMMENTS_CSV = "ctrip_guizhou_comments.csv"
OUTPUT_STATS_CSV = "ctrip_guizhou_stats.csv"


def init_driver(headless: bool = False) -> webdriver.Chrome:
    """
    初始化 Selenium Chrome 浏览器，加入一些简单的反爬配置：
    - 设置 User-Agent，模拟正常浏览器访问
    - 去掉“Chrome 正在受到自动测试软件的控制”等自动化标识
    - 可选：无头模式（不弹出浏览器窗口）
    """
    options = Options()

    # 是否开启无头模式（不显示浏览器窗口）
    if headless:
        options.add_argument("--headless=new")

    # 设置一个常见的桌面浏览器 User-Agent
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )

    # 一些常见的反爬配置：关闭自动化标识
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)

    # 关闭“保存密码”等自动化弹窗（可选）
    prefs = {
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
    }
    options.add_experimental_option("prefs", prefs)

    # 根据你的 chromedriver 路径进行设置
    # 如果 chromedriver 已添加到 PATH 中，可以直接 Service() 不传路径
    service = Service()  # 默认从 PATH 中寻找 chromedriver

    driver = webdriver.Chrome(service=service, options=options)

    # 进一步在运行时修改 webdriver 特征
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": """
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """
        },
    )

    # 设置页面加载超时时间（秒）
    driver.set_page_load_timeout(30)

    return driver


def random_wait(min_sec: float = 2.0, max_sec: float = 5.0) -> None:
    """
    在指定时间范围内随机等待，
    用于模拟正常用户浏览行为，降低被识别为爬虫的风险。
    """
    time.sleep(random.uniform(min_sec, max_sec))


def extract_total_comments(driver) -> Optional[Dict]:
    """
    提取评论区的总体统计数据，包括热度。
    
    返回字典，包含：
    - total_comments: 总评论数
    - average_score: 平均分
    - good_comments: 好评数
    - bad_comments: 差评数
    - consumer_comments: 消费后评价数
    - heat_score: 热度 (新增)
    """
    stats = {
        "total_comments": "",
        "average_score": "",
        "good_comments": "",
        "bad_comments": "",
        "consumer_comments": "",
        "heat_score": ""
    }

    try:
        # 0. 提取热度 (Heat Score)
        # 结构示例: <div class="heatScoreView"><div class="heatScoreText">3.0</div></div>
        try:
            heat_el = driver.find_element(By.CSS_SELECTOR, ".heatScoreView .heatScoreText")
            stats["heat_score"] = heat_el.text.strip()
        except NoSuchElementException:
            # 尝试其他可能的热度结构
            try:
                heat_el = driver.find_element(By.XPATH, "//div[contains(@class,'heatScoreText')]")
                stats["heat_score"] = heat_el.text.strip()
            except NoSuchElementException:
                pass # 没找到热度也不影响其他数据

        # 1. 优先尝试从 .hotTags 结构中提取数量 (用户反馈的最新结构)
        # 结构示例：<div class="hotTags"><span class="hotTag current">全部(36580)</span>...</div>
        try:
            hot_tags = driver.find_elements(By.CSS_SELECTOR, ".hotTags .hotTag")
            if hot_tags:
                for tag in hot_tags:
                    text = tag.text.strip()
                    # 提取括号内的数字
                    m = re.search(r"\((\d+)\)", text)
                    if not m:
                        continue
                    count = m.group(1)
                    
                    if "全部" in text:
                        stats["total_comments"] = count
                    elif "好评" in text:
                        stats["good_comments"] = count
                    elif "差评" in text:
                        stats["bad_comments"] = count
                    elif "消费后评价" in text:
                        stats["consumer_comments"] = count
            
            # 尝试提取评分 (通常在 hotTags 附近或上方)
            # 查找包含 "/5分" 的文本元素
            score_els = driver.find_elements(By.XPATH, "//*[contains(text(), '/5分')]")
            for el in score_els:
                m_score = re.search(r"(\d+(\.\d+)?)/5分", el.text)
                if m_score:
                    stats["average_score"] = m_score.group(1)
                    break

            if stats["total_comments"]:
                print(f"[信息] 通过 .hotTags 提取到统计数据: {stats}")
                return stats
        except Exception as e:
            print(f"[调试] 解析 .hotTags 出错: {e}")

        # 2. 备用方案：尝试定位包含统计信息的容器
        # 通常是一个包含 "全部"、"好评" 等关键词的区域
        stat_blocks = driver.find_elements(
            By.XPATH, 
            "//div[contains(text(), '全部') and contains(text(), '好评')] | "
            "//ul[contains(@class, 'comment') or contains(@class, 'filter')]"
        )
        
        full_text = ""
        for block in stat_blocks:
            text = block.text.strip()
            # 简单的验证：是否包含数字和关键词
            if "全部" in text and re.search(r'\d+', text):
                full_text = text
                break
        
        if not full_text:
            # 备用方案：尝试从页面顶部或 Tab 栏获取
            try:
                tab_text = driver.find_element(By.XPATH, "//*[contains(text(),'点评') or contains(text(),'评论')]").text
                m = re.search(r"\((\d+)\)", tab_text)
                if m:
                    stats["total_comments"] = m.group(1)
            except NoSuchElementException:
                pass
            return stats

        # 解析文本
        # 示例文本: 用户点评(36580) 4.6/5分 全部(36580) 好评(23381) 消费后评价(22934) 差评(1236)
        
        # 提取评分 (e.g., 4.6/5分)
        m_score = re.search(r"(\d+(\.\d+)?)/5分", full_text)
        if m_score:
            stats["average_score"] = m_score.group(1)
            
        # 提取各个数量
        patterns = {
            "total_comments": [r"全部\((\d+)\)", r"用户点评\((\d+)\)"],
            "good_comments": [r"好评\((\d+)\)"],
            "bad_comments": [r"差评\((\d+)\)"],
            "consumer_comments": [r"消费后评价\((\d+)\)"]
        }
        
        for key, pats in patterns.items():
            for pat in pats:
                m = re.search(pat, full_text)
                if m:
                    stats[key] = m.group(1)
                    break
                    
        print(f"[信息] 提取到统计数据: {stats}")
        return stats

    except Exception as e:
        print(f"[警告] 提取统计数据时出错: {e}")
        return stats


def go_to_comment_tab(driver, wait: WebDriverWait) -> None:
    """
    从景点详情页切换到“点评/评论”Tab。

    注：具体页面结构可能有变化，如果定位不到，请在浏览器 F12 里检查
        当前“点评”Tab 的 XPath / CSS 选择器，并在此函数中进行调整。
    """
    try:
        # 找到包含“点评”或“评论”字样的 Tab 按钮
        comment_tab = wait.until(
            EC.element_to_be_clickable(
                (
                    By.XPATH,
                    "//a[contains(., '点评') or contains(., '评论')]",
                )
            )
        )
        comment_tab.click()
        random_wait()
    except TimeoutException:
        print("[警告] 在页面中未能找到“点评/评论” Tab，请检查 XPath 是否需要调整")
    except Exception as e:
        print(f"[警告] 切换到点评 Tab 时发生异常: {e}")


def parse_comment_items(driver) -> tuple[List[Dict], Optional[str]]:
    """
    解析当前页面上的评论列表，返回评论数据列表。
    
    返回：
    - results: 评论数据列表
    - avg_score: 页面中发现的平均评分（如 "4.6"），如果没有发现则为 None
    
    返回字段：
    - user_name: 用户名
    - content: 评论内容
    - rating:  用户评分（如 4.5 / 5 或 “5分” 等）
    - publish_time: 评论发布时间
    - ip_location: IP 属地（如 “IP属地：贵州”）
    """
    results: List[Dict] = []
    found_avg_score = None

    # 下面的 XPath 是通用写法，如有需要可根据实际 DOM 调整
    try:
        # 尝试获取滚动区域内的评论块
        # 排除包含统计信息的 header 块 (通常统计块会包含 "用户点评" 或 "全部")
        comment_blocks = driver.find_elements(
            By.XPATH,
            "//div[contains(@class,'comment') and not(contains(@class,'reply')) and not(contains(text(), '用户点评'))]"
            " | //div[contains(@class,'review') and contains(@class,'item')]"
        )
    except Exception as e:
        print(f"[警告] 获取评论块时发生异常: {e}")
        return results, None

    if not comment_blocks:
        print("[提示] 当前页面未找到评论块，可能是页面结构变化或需要下拉加载更多。")
        return results, None

    for block in comment_blocks:
        try:
            full_text = block.text.strip()
            # 过滤掉统计头信息块：如果包含大量统计关键词，且字数较少或者是头部信息
            if "用户点评" in full_text and "好评" in full_text and "差评" in full_text:
                continue

            # 1. 提取用户名
            # 通常在评论块顶部，或者包含 user/name 类的元素
            user_name = ""
            try:
                user_el = block.find_element(
                    By.XPATH, 
                    ".//div[contains(@class,'userName')]"
                )
                user_name = user_el.text.strip()
            except NoSuchElementException:
                # 备用方案：尝试从 full_text 的第一行提取（如果是纯文本块）
                lines = full_text.split('\n')
                if lines:
                    possible_name = lines[0].strip()
                    # 简单的过滤：如果不是日期、不是评分，可能就是用户名
                    if len(possible_name) < 20 and not re.search(r'\d{4}-\d{2}', possible_name):
                         user_name = possible_name
            
            # 2. 提取评论内容
            try:
                content_el = block.find_element(
                    By.XPATH,
                    ".//div[contains(@class,'content') or contains(@class,'comment')]",
                )
                content_text = content_el.text.strip()
            except NoSuchElementException:
                content_text = ""
            
            # 如果没提取到专门的 content 元素，可能 full_text 里包含了所有信息
            # 这时需要把用户名从 content 中剔除（如果 content 包含了用户名）
            if not content_text and full_text:
                content_text = full_text

            # 清洗 content：去除换行符、回车符、制表符
            content_text = re.sub(r'[\r\n\t]+', ' ', content_text)
            
            # 尝试从 content 中移除用户名（如果它出现在开头）
            if user_name and content_text.startswith(user_name):
                content_text = content_text[len(user_name):].strip()

            # 【新增】检测 content 是否为纯评分格式 "4.6 /5分"
            # 如果是，提取分数作为平均分，并跳过此条（不存入评论列表）
            score_match = re.match(r"^(\d+(\.\d+)?)\s*/5分$", content_text)
            if score_match:
                found_avg_score = score_match.group(1)
                continue

            # 【新增】检测 content 是否为纯日期+IP格式 "2024-12-09IP属地：北京"
            if re.search(r"^\d{4}-\d{2}-\d{2}\s*IP属地[：:]", content_text):
                continue

            # 3. 用户评分
            try:
                rating_el = block.find_element(
                    By.XPATH,
                    ".//span[contains(@class,'score') or contains(@class,'rating')]",
                )
                rating_text = rating_el.text.strip()
            except NoSuchElementException:
                rating_text = ""

            # 4. 评论时间和 IP 属地
            publish_time = ""
            ip_location = ""
            try:
                # 尝试查找包含日期和IP的元素
                # 常见格式：2025-03-02IP属地：贵州
                info_el = block.find_element(
                    By.XPATH,
                    ".//span[contains(@class,'date') or contains(@class,'time') or contains(text(), 'IP属地')]",
                )
                info_text = info_el.text.strip()
                
                # 提取日期 (YYYY-MM-DD)
                m_date = re.search(r"(\d{4}-\d{2}-\d{2})", info_text)
                if m_date:
                    publish_time = m_date.group(1)
                
                # 提取 IP 属地
                m_ip = re.search(r"IP属地[：:]\s*(\S+)", info_text)
                if m_ip:
                    ip_location = m_ip.group(1)
                elif "IP属地" in info_text:
                     parts = info_text.split("IP属地")
                     if len(parts) > 1:
                         ip_location = parts[1].strip(":： ")

            except NoSuchElementException:
                # 如果找不到专门的元素，尝试从整个 block text 中提取
                m_date = re.search(r"(\d{4}-\d{2}-\d{2})", full_text)
                if m_date:
                    publish_time = m_date.group(1)
                
                m_ip = re.search(r"IP属地[：:]\s*(\S+)", full_text)
                if m_ip:
                    ip_location = m_ip.group(1)

            # 如果完全为空，就跳过
            if not content_text and not rating_text and not publish_time:
                continue

            results.append(
                {
                    "user_name": user_name,
                    "content": content_text,
                    "rating": rating_text,
                    "publish_time": publish_time,
                    "ip_location": ip_location
                }
            )
        except Exception:
            continue

    return results, found_avg_score


def click_next_page(driver, wait: WebDriverWait) -> bool:
    """
    点击评论分页中的“下一页”按钮。
    如果成功点击并加载下一页，返回 True；否则返回 False。

    注意：
        需要根据实际 DOM 调整 XPath。
    """
    try:
        # 携程常见分页“下一页”按钮可能包含类名 next / 下一页 文本等
        next_btn = wait.until(
            EC.presence_of_element_located(
                (
                    By.XPATH,
                    "//a[contains(@class,'next') and not(contains(@class,'disabled'))]"
                    " | //a[contains(text(),'下一页') and not(contains(@class,'disabled'))]",
                )
            )
        )
        # 【优化】使用 JS 点击，避免被浮层遮挡导致 element click intercepted 报错
        driver.execute_script("arguments[0].scrollIntoView(false);", next_btn)
        random_wait(0.5, 1.0)
        driver.execute_script("arguments[0].click();", next_btn)
        
        random_wait()
        return True
    except TimeoutException:
        print("[提示] 未找到可点击的下一页按钮，可能已经是最后一页。")
        return False
    except Exception as e:
        print(f"[警告] 点击下一页时发生异常: {e}")
        return False


def save_to_csv(
    name: str,
    rows: List[Dict],
    scenic_name: str,
    output_path: str,
) -> None:
    """
    将爬取到的数据写入 CSV 文件 (追加模式)。

    字段包括：
    - name          景区名称 (用户要求列名为 name)
    - user_name     用户名
    - content       单条评论内容
    - rating        用户评分
    - publish_time  评论时间
    - ip_location   IP 属地
    - likes         点赞数
    """
    if not rows:
        print("[警告] 没有可写入 CSV 的评论数据。")
        return

    file_exists = False
    try:
        with open(output_path, "r", encoding="utf-8-sig") as f:
            file_exists = True
    except FileNotFoundError:
        pass

    with open(output_path, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        
        if not file_exists:
            writer.writerow(
                ["name", "scenic_name","user_name", "content", "rating", "publish_time", "ip_location", "likes"]
            )

        for row in rows:
            user_name = row.get("user_name", "")
            content =  row.get("content", "")
            rating = row.get("rating", "")
            publish_time = row.get("publish_time", "")
            ip_location = row.get("ip_location", "")
            likes = ""  # 初始化

            if content == "/5分":
                continue
            
            # 简单的评分前缀处理
            parts = content.split(" ")
            if parts and parts[0] in ["5分", "4分", "3分", "2分", "1分"]:
                rating = parts[0]
                content = " ".join(parts[2:]) if len(parts) > 2 else ""

            # 检测 content 末尾是否出现 " 2025-03-02IP属地：贵州 11" 这类格式（含点赞数）
            m = re.search(r'(\d{4}-\d{2}-\d{2})IP属地[：:]\S*\s+(\d+)$', content)
            if m:
                # 提取日期并放入 publish_time
                if not publish_time:
                    publish_time = m.group(1)
                # 提取点赞数
                likes = m.group(2)
                # 从 content 中移除该段
                content = re.sub(r'\s*\d{4}-\d{2}-\d{2}IP属地[：:]\S*\s*\d+$', '', content).strip()
            else:
                # 原逻辑：仅检测日期+IP属地，无点赞数
                m = re.search(r'(\d{4}-\d{2}-\d{2})IP属地[：:]', content)
                if m:
                    if not publish_time:
                        publish_time = m.group(1)
                    content = re.sub(r'\s*\d{4}-\d{2}-\d{2}IP属地[：:]\S*$', '', content).strip()
            
            # 如果 ip_location 为空，尝试从 content 再次提取（虽然 parse_comment_items 已做过）
            if not ip_location:
                 continue

            writer.writerow(
                [
                    name,
                    scenic_name,
                    user_name,
                    content,
                    rating,
                    publish_time,
                    ip_location,
                    likes,
                ]
            )

    print(f"[完成] 共写入 {len(rows)} 条评论到 CSV: {output_path}")


def save_stats_to_csv(stats: Dict, name: str, scenic_name: str, output_path: str) -> None:
    """
    保存总体统计数据到 CSV
    """
    if not stats:
        return
    
    file_exists = False
    try:
        with open(output_path, "r", encoding="utf-8-sig") as f:
            file_exists = True
    except FileNotFoundError:
        pass
        
    with open(output_path, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        # 如果是新文件，写入表头
        if not file_exists:
            writer.writerow(["name","scenic_name", "total_comments", "average_score", "good_comments", "bad_comments", "consumer_comments", "heat_score"])
        
        writer.writerow([
            name,
            scenic_name,
            stats.get("total_comments", ""),
            stats.get("average_score", ""),
            stats.get("good_comments", ""),
            stats.get("bad_comments", ""),
            stats.get("consumer_comments", ""),
            stats.get("heat_score", "")
        ])
    print(f"[完成] 已追加总体统计数据到 CSV: {output_path}")


def run_spider(name: str, target_url: str):
    driver = None
    try:
        driver = init_driver(headless=False)
        wait = WebDriverWait(driver, 15)

        print(f"[信息] 正在打开页面：{target_url}")
        driver.get(target_url)
        
        # 【优化】增加等待时间，模拟真人浏览
        print("[信息] 页面加载中，随机等待 3-6 秒...")
        random_wait(3.0, 6.0)

        # 获取景点名称（一般在页面标题 h1 中）
        try:
            scenic_name_el = wait.until(
                EC.presence_of_element_located(
                    (By.XPATH, "//h1 | //h1[contains(@class,'title')]")
                )
            )
            scenic_name = scenic_name_el.text.strip()
        except TimeoutException:
            scenic_name = "未知景点"
        print(f"[信息] 景点名称：{scenic_name}")


        # 切换到“点评/评论” Tab（如果当前页面已经是评论页，则此步骤可能失败，可忽略）
        go_to_comment_tab(driver, wait)

        # 获取总评论数量（如果能识别到）
        stats = extract_total_comments(driver)
        
        all_rows: List[Dict] = []
        current_page = 1

        while current_page <= MAX_PAGES:
            print(f"[信息] 正在解析第 {current_page} 页评论...")
            random_wait()

            page_rows, avg_score_in_page = parse_comment_items(driver)
            
            # 如果在评论列表中发现了平均评分，且 stats 中没有评分，则补充进去
            if avg_score_in_page and stats and not stats.get("average_score"):
                 stats["average_score"] = avg_score_in_page
                 print(f"[信息] 从评论列表中提取到平均评分: {avg_score_in_page}")
                 
            print(f"[信息] 第 {current_page} 页解析到 {len(page_rows)} 条评论。")

            all_rows.extend(page_rows)

            # 仅爬取前 MAX_PAGES 页，避免过多请求
            if current_page >= MAX_PAGES:
                break

            has_next = click_next_page(driver, wait)
            if not has_next:
                break

            current_page += 1

        if stats:
            print(f"[信息] 统计数据：{stats}")
            # 保存统计数据到单独 CSV
            save_stats_to_csv(stats, name,scenic_name, OUTPUT_STATS_CSV)
        else:
            print("[提示] 未能可靠识别总评论数与评分信息。")

        print(f"[信息] 共获取 {len(all_rows)} 条评论数据（最多 {MAX_PAGES} 页）。")

        # 保存到 CSV
        save_to_csv(
            name=name,
            rows=all_rows,
            scenic_name=scenic_name,
            output_path=OUTPUT_COMMENTS_CSV,
        )

    except WebDriverException as e:
        print(f"[错误] 浏览器驱动相关异常：{e}")
    except Exception as e:
        print(f"[错误] 未知异常：{e}")
    finally:
        if driver is not None:
            driver.quit()
            print("[信息] 浏览器已关闭。")


def main():
    # 示例调用
    run_spider("龙宫风景区", TARGET_URL)


if __name__ == "__main__":
    main()