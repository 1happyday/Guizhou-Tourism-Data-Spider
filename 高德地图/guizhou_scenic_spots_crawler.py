# -*- coding: utf-8 -*-
"""
功能：调用高德地图 Web 服务 POI 搜索 API，获取贵州省 5A/4A/3A 景区数据，
      进行数据清洗，并按市州输出 CSV + 生成柱状图。

依赖包安装（在命令行中执行）：
    pip install requests pandas matplotlib

使用前准备：
1. 注册高德开放平台开发者账号：https://lbs.amap.com/
2. 创建应用，申请「Web服务」类型的 Key
3. 将申请到的 Key 填入下面的 AMAP_KEY 变量中
"""

import time
import re
import os
from typing import List, Dict

import requests
import pandas as pd
import matplotlib.pyplot as plt

# 在这里填写你自己的高德 Web 服务 API Key
AMAP_KEY = "0b6748f6cbb969d92ef42dc72eac3525"

# 高德 POI 关键字搜索接口地址（文本搜索）
# 官方文档： https://lbs.amap.com/api/webservice/guide/api/search
AMAP_POI_URL = "https://restapi.amap.com/v3/place/text"

# 为了严格控制请求频率，记录上一次请求时间
_last_request_time = 0.0


def wait_for_rate_limit(min_interval: float = 1.0) -> None:
    """
    控制请求间隔的简单函数。
    高德 Web 服务 API 建议避免高频访问，这里保证两次请求间隔 ≥ min_interval 秒。
    """
    global _last_request_time
    now = time.time()
    delta = now - _last_request_time
    if delta < min_interval:
        time.sleep(min_interval - delta)
    _last_request_time = time.time()


def request_with_retry(params: Dict, max_retries: int = 3, timeout: int = 10) -> Dict:
    """
    带重试机制的 GET 请求封装。

    参数说明：
    - params: dict，HTTP GET 请求的查询参数，必须包含 key、keywords、city 等
    - max_retries: int，最大重试次数（包括首次请求）
    - timeout: int，请求超时时间（秒）

    返回值：
    - 正常时：返回解析后的 JSON dict
    - 失败时：返回空 dict {}
    """
    for attempt in range(1, max_retries + 1):
        try:
            # 控制请求间隔，避免超频
            wait_for_rate_limit(min_interval=1.0)

            response = requests.get(AMAP_POI_URL, params=params, timeout=timeout)
            if response.status_code != 200:
                print(f"[警告] HTTP 状态码异常: {response.status_code}，第 {attempt} 次重试")
                continue

            data = response.json()
            # 高德 Web 服务 API 返回字段：
            # - status: "1" 表示请求成功，"0" 表示失败
            # - info: 文字描述错误信息
            if data.get("status") != "1":
                print(f"[警告] 高德返回错误: info={data.get('info')}，"
                      f"infocode={data.get('infocode')}，第 {attempt} 次重试")
                continue

            return data
        except Exception as e:
            print(f"[异常] 请求出错: {e}，第 {attempt} 次重试")
            # 简单退避等待
            time.sleep(2)

    print("[错误] 多次重试后仍无法成功获取数据，请检查网络或 Key 配置")
    return {}


def extract_level_from_name(name: str) -> str:
    """
    根据景区名称中的文字，尽可能提取出 A 级（5A/4A/3A）信息。

    示例：
    - "黄果树瀑布5A级景区"  -> "5A"
    - "国家4A级旅游景区"   -> "4A"
    - "某某3A景区"         -> "3A"
    - 其他无法识别的返回 "未知"
    """
    if not name:
        return "未知"

    # 先找类似 "5A"、"4A"、"3A"
    m = re.search(r"([345])A", name.upper())
    if m:
        return f"{m.group(1)}A"

    # 找 "5A级"、"4A级"
    m = re.search(r"([345])A级", name)
    if m:
        return f"{m.group(1)}A"

    # 找 "5A级景区"、"五A级景区" 等，这里主要覆盖数字形式
    return "未知"


def normalize_level(level: str) -> str:
    """
    统一等级格式：
    - 例如："5A级"、"国家5A级景区"、"AAAAA" 都尽量归一到 "5A"
    - 不满足条件的一律为 "未知"
    """
    if not level:
        return "未知"

    text = str(level).upper()

    # 先用正则找 "5A"、"4A"、"3A"
    m = re.search(r"([345])A", text)
    if m:
        return f"{m.group(1)}A"

    # 再找 A 的个数：AAAAA -> 5A
    if "AAAAA" in text:
        return "5A"
    if "AAAA" in text:
        return "4A"
    if "AAA" in text:
        return "3A"

    return "未知"


def get_amap_data() -> pd.DataFrame:
    """
    调用高德 POI 搜索 API，分级别获取贵州省 5A/4A/3A 景区数据。

    使用接口：文本关键字搜索
    URL: https://restapi.amap.com/v3/place/text
    关键参数说明（部分）：
    - key:      高德 Web 服务 API Key（必填）
    - keywords: 关键字，本例用 "5A景区" / "4A景区" / "3A景区"
    - types:    POI 类型，本例用 "110000"（景点类）
    - city:     城市/省份，这里使用贵州省的行政区划代码 "520000"
    - citylimit: 是否限制在 city 范围内，本例设为 "false"（不强制）
    - offset:   每页记录数（1~25），本例用 20
    - page:     页码，从 1 开始，最多 100
    - extensions: 返回结果控制，"all" 表示返回扩展信息（biz_ext 中有评分、营业时间）
    """
    if not AMAP_KEY or "在这里填写" in AMAP_KEY:
        raise ValueError("请先在代码中填写有效的 AMAP_KEY 再运行！")

    all_records: List[Dict] = []

    # 按等级顺序获取：5A -> 4A -> 3A
    level_keywords = ["5A", "4A", "3A"]

    for level_kw in level_keywords:
        print(f"开始获取 {level_kw} 景区数据...")
        page = 1
        while True:
            params = {
                "key": AMAP_KEY,
                "keywords": f"{level_kw}景区",
                "types": "110000",         # 110000 为景点类 POI
                "city": "520000",          # 贵州省 adcode：520000
                "citylimit": "false",
                "output": "json",
                "offset": 20,
                "page": page,
                "extensions": "all"
            }

            data = request_with_retry(params)
            if not data:
                break

            pois = data.get("pois", [])
            if not pois:
                # 没有更多数据
                print(f"{level_kw} 景区数据抓取结束，共 {page - 1} 页")
                break

            for poi in pois:
                name = poi.get("name", "")
                cityname = poi.get("cityname", "")  # 市
                adname = poi.get("adname", "")      # 区 / 县
                address = poi.get("address", "")

                # location 格式为 "lng,lat"
                location = poi.get("location", "")
                lng, lat = "", ""
                if location and "," in location:
                    lng, lat = location.split(",", 1)

                # 扩展字段 biz_ext 中可能包含 rating / cost / opentime
                biz_ext = poi.get("biz_ext") or {}
                if isinstance(biz_ext, dict):
                    rating = biz_ext.get("rating", "")
                    opening_time = biz_ext.get("opentime", "")
                else:
                    rating = ""
                    opening_time = ""

                # 高德 POI 接口一般不直接返回简介，这里预留字段
                intro = poi.get("intro", "")

                # 优先用景区名称中解析出来的等级，其次用当前循环的等级关键字
                level_from_name = extract_level_from_name(name)
                level = level_from_name if level_from_name != "未知" else f"{level_kw}"

                all_records.append(
                    {
                        "name": name,
                        "city": cityname,
                        "district": adname,
                        "address": address,
                        "lng": lng,
                        "lat": lat,
                        "level": level,
                        "rating": rating,
                        "opening_time": opening_time,
                        "intro": intro,
                    }
                )

            print(f"  已获取 {level_kw} 景区第 {page} 页，当前累积 {len(all_records)} 条记录")
            page += 1

            # 高德单接口最大页数为 100，保险起见做个限制
            if page > 100:
                print(f"[提示] {level_kw} 景区已达 100 页上限，停止翻页")
                break

    df = pd.DataFrame(all_records)
    print(f"所有等级抓取完成，共 {len(df)} 条原始记录")
    return df


def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    对原始数据进行清洗：
    1. 去重：同名 + 同地址视为同一景区，且保留等级更高的一条记录
    2. 补全缺失值：等级为空统一标记为 "未知"
    3. 统一等级格式：如 "5A级" -> "5A"、"AAAAA" -> "5A"
    """
    if df.empty:
        print("[警告] 输入数据为空，跳过清洗")
        return df

    # 统一等级格式
    df["level"] = df["level"].apply(normalize_level)

    # 等级排序权重，方便去重时保留等级高的记录
    level_order_map = {
        "5A": 3,
        "4A": 2,
        "3A": 1,
        "未知": 0,
    }
    df["level_order"] = df["level"].map(level_order_map).fillna(0).astype(int)

    # 去重前排序：先按景区名、地址排序，再按照 level_order 从高到低
    # 强制转换 name 和 address 为字符串，防止 API 返回空列表 [] 导致排序/去重报错 (unhashable type: 'list')
    df["name"] = df["name"].astype(str)
    df["address"] = df["address"].astype(str)

    df_sorted = df.sort_values(
        by=["name", "address", "level_order"], ascending=[True, True, False]
    )

    # 按 (name, address) 去重，保留每组中等级最高的那条
    df_dedup = df_sorted.drop_duplicates(subset=["name", "address"], keep="first")

    # 补全缺失等级为 "未知"
    df_dedup["level"] = df_dedup["level"].fillna("未知")

    # 其他字段可以视情况填充，这里示例：
    df_dedup["rating"] = df_dedup["rating"].fillna("")
    df_dedup["opening_time"] = df_dedup["opening_time"].fillna("")
    df_dedup["intro"] = df_dedup["intro"].fillna("")

    # 去掉辅助列
    df_clean = df_dedup.drop(columns=["level_order"])

    print(f"数据清洗完成：去重前 {len(df)}, 去重后 {len(df_clean)}")
    return df_clean


def save_to_csv(df: pd.DataFrame, output_dir: str = "./output") -> None:
    """
    将清洗后的数据按市州分组保存为 CSV 文件，并额外保存一个总表。

    输出说明：
    - output/guizhou_a_scenic_all.csv              所有景区汇总
    - output/guizhou_a_scenic_{city}.csv          按 city 字段拆分
    """
    if df.empty:
        print("[警告] 无数据可保存")
        return

    os.makedirs(output_dir, exist_ok=True)

    # 保存汇总表
    all_path = os.path.join(output_dir, "guizhou_a_scenic_all.csv")
    df.to_csv(all_path, index=False, encoding="utf-8-sig")
    print(f"已保存汇总数据: {all_path}")

    # 按市州分组保存
    for city, group in df.groupby("city"):
        city_name = city if city else "未知市州"
        filename = f"guizhou_a_scenic_{city_name}.csv"
        filepath = os.path.join(output_dir, filename)
        group.to_csv(filepath, index=False, encoding="utf-8-sig")
        print(f"已保存 {city_name} 数据: {filepath}")


def plot_city_distribution(df: pd.DataFrame, output_path: str = "./output/guizhou_a_scenic_bar.png") -> None:
    """
    使用 matplotlib 绘制贵州省各市州 A 级景区数量柱状图。

    横轴：市州
    纵轴：景区数量
    """
    if df.empty:
        print("[警告] 无数据可用于绘图")
        return

    city_counts = df["city"].fillna("未知市州").value_counts().sort_values(ascending=False)

    plt.figure(figsize=(10, 6))
    plt.bar(city_counts.index, city_counts.values, color="#4C72B0")
    plt.xlabel("市州")
    plt.ylabel("A级景区数量")
    plt.title("贵州省各市州A级景区数量统计")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    plt.savefig(output_path, dpi=150)
    print(f"柱状图已保存到: {output_path}")

    # 如不需要弹出窗口，可注释掉下面一行
    # plt.show()
    plt.close()


def main():
    # 1. 调用高德 API 抓取原始数据
    df_raw = get_amap_data()

    # 2. 数据清洗
    df_clean = clean_data(df_raw)

    # 3. 保存 CSV
    save_to_csv(df_clean, output_dir="./output")

    # 4. 绘制柱状图
    plot_city_distribution(df_clean, output_path="./output/guizhou_a_scenic_bar.png")

    # 5. 打印部分结果示例
    print("\n数据示例（清洗后前 5 行）：")
    print(df_clean.head())


if __name__ == "__main__":
    main()