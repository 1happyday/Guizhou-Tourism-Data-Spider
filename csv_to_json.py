import csv
import json
import os
import glob

# 获取所有csv文件路径
csv_files = glob.glob('**/*.csv', recursive=True)

for csv_file in csv_files:
    # 构建输出json文件路径
    json_file = csv_file.replace('.csv', '.json')
    
    # 读取csv文件
    with open(csv_file, 'r', encoding='utf-8') as f:
        # 使用csv.DictReader读取，自动处理表头
        reader = csv.DictReader(f)
        # 转换为字典列表
        data = list(reader)
    
    # 写入json文件
    with open(json_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f'转换完成: {csv_file} -> {json_file}')

print('所有csv文件已转换为json格式!')