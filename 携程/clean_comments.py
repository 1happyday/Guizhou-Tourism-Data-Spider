# -*- coding: utf-8 -*-
"""
功能：对 ctrip_guizhou_comments.csv 进行数据清洗，去除重复行。
"""

import pandas as pd
import os

def clean_csv(file_path):
    if not os.path.exists(file_path):
        print(f"[错误] 文件不存在: {file_path}")
        return

    print(f"[信息] 正在读取文件: {file_path}")
    try:
        df = pd.read_csv(file_path, encoding='utf-8-sig')
    except Exception as e:
        print(f"[错误] 读取失败: {e}")
        return

    initial_count = len(df)
    if initial_count == 0:
        print("[提示] 文件为空。")
        return
        
    print(f"[信息] 原始数据量: {initial_count} 条")

    # 根据文件类型决定去重逻辑
    if "comments" in file_path:
        # 评论表去重逻辑：name, scenic_name, user_name, content 相同即为重复
        subset = ['name', 'scenic_name', 'user_name', 'content']
        # 检查列是否存在
        subset = [c for c in subset if c in df.columns]
        df_cleaned = df.drop_duplicates(subset=subset, keep='first')
    else:
        # 统计表或其他表：全行匹配去重
        df_cleaned = df.drop_duplicates(keep='first')

    final_count = len(df_cleaned)
    removed_count = initial_count - final_count

    print(f"[信息] 清洗完毕。删除了 {removed_count} 条重复数据。剩余 {final_count} 条。")

    try:
        df_cleaned.to_csv(file_path, index=False, encoding='utf-8-sig')
        print(f"[完成] 已保存: {file_path}")
    except Exception as e:
        print(f"[错误] 保存失败: {e}")

if __name__ == "__main__":
    files = [
        r"d:\11study\Xianyu\贵州旅游可视化\爬虫\ctrip_guizhou_comments.csv",
        r"d:\11study\Xianyu\贵州旅游可视化\爬虫\ctrip_guizhou_stats.csv"
    ]
    for target_file in files:
        clean_csv(target_file)
