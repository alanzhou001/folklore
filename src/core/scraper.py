import requests
import re
import os
import time
import random
import json
from datetime import datetime
from typing import Set, Tuple
from ..utils.config import Config

def save_progress(progress_file: str, downloaded: Set[str], failed: Set[str]):
    """保存下载进度到JSON文件"""
    progress_data = {
        'downloaded': list(downloaded),
        'failed': list(failed),
        'last_update': datetime.now().isoformat()
    }
    with open(progress_file, 'w', encoding='utf-8') as f:
        json.dump(progress_data, f, ensure_ascii=False, indent=2)

def load_progress(progress_file: str) -> Tuple[Set[str], Set[str]]:
    """从JSON文件加载下载进度"""
    if os.path.exists(progress_file):
        try:
            with open(progress_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return set(data.get('downloaded', [])), set(data.get('failed', []))
        except Exception as e:
            print(f"加载进度文件失败: {e}")
    return set(), set()

def download_page_with_retry(url: str, file_path: str, 
                           max_retries: int = None, 
                           retry_delay: int = None, 
                           timeout: int = None) -> bool:
    """下载网页并重试"""
    max_retries = max_retries or Config.MAX_RETRIES
    retry_delay = retry_delay or Config.RETRY_DELAY
    timeout = timeout or Config.REQUEST_TIMEOUT
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }
    
    for attempt in range(max_retries + 1):
        try:
            print(f"正在下载: {url}" + (f" (重试 {attempt}/{max_retries})" if attempt > 0 else ""))
            
            response = requests.get(url, headers=headers, timeout=timeout)
            response.raise_for_status()
            
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(response.text)
            print(f"  -> 成功: 已保存为 {file_path}")
            return True
            
        except requests.exceptions.RequestException as e:
            error_msg = f"  -> 错误: {e}"
            if attempt < max_retries:
                print(f"{error_msg} (将在 {retry_delay} 秒后重试)")
                time.sleep(retry_delay)
            else:
                print(f"{error_msg} (已达到最大重试次数)")
                return False
    
    return False

def process_and_download_from_txt_with_progress(txt_file_path: str,
                                              base_url: str = None,
                                              output_dir: str = None, 
                                              progress_file: str = None,
                                              retry_failed: bool = False, 
                                              save_interval: int = None):
    """从TXT文件处理并下载"""
    base_url = base_url or Config.BASE_URL
    output_dir = output_dir or Config.DOWNLOAD_DIR
    progress_file = progress_file or Config.PROGRESS_FILE
    save_interval = save_interval or Config.SAVE_INTERVAL
    
    regex_pattern = r'href="([^"]+\.html)"'
    
    # 创建输出目录
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
        print(f"已创建目录: {output_dir}")

    # 加载进度
    downloaded_files, failed_files = load_progress(progress_file)
    print(f"已加载进度: {len(downloaded_files)} 个已下载文件, {len(failed_files)} 个失败文件")

    # 读取TXT文件
    try:
        if not os.path.exists(txt_file_path):
            print(f"错误: 文件 '{txt_file_path}' 不存在.")
            return

        with open(txt_file_path, 'r', encoding='utf-8') as f:
            lines = [line.strip() for line in f if line.strip()]
            
    except Exception as e:
        print(f"读取文件时发生错误: {e}")
        return

    # 提取所有文件名
    all_files = []
    for line in lines:
        match = re.search(regex_pattern, line)
        if match:
            all_files.append(match.group(1))
        else:
            print(f"警告: 在 \"{line[:50]}...\" 中未找到匹配的链接.")

    # 确定要下载的文件列表
    if retry_failed:
        files_to_download = [f for f in failed_files if f in all_files]
        print(f"重试模式: 将重试 {len(files_to_download)} 个失败的文件")
        failed_files.clear()
    else:
        files_to_download = [f for f in all_files if f not in downloaded_files]
        print(f"断点续传模式: 跳过 {len(downloaded_files)} 个已下载文件，剩余 {len(files_to_download)} 个文件")

    if not files_to_download:
        print("所有文件都已下载完成！")
        return

    # 开始下载
    success_count = 0
    fail_count = 0
    
    for i, filename in enumerate(files_to_download, 1):
        full_url = base_url + filename
        output_file_path = os.path.join(output_dir, filename)
        
        print(f"\n[{i}/{len(files_to_download)}] 处理文件: {filename}")
        
        # 跳过已存在文件
        if os.path.exists(output_file_path) and not retry_failed:
            print(f"  -> 跳过: 文件已存在")
            downloaded_files.add(filename)
            continue
        
        # 下载文件
        if download_page_with_retry(full_url, output_file_path):
            downloaded_files.add(filename)
            failed_files.discard(filename)
            success_count += 1
        else:
            failed_files.add(filename)
            fail_count += 1
        
        # 定期保存进度
        if i % save_interval == 0:
            save_progress(progress_file, downloaded_files, failed_files)
            print(f"  -> 进度已保存 ({i}/{len(files_to_download)})")
        
        # 随机间隔暂停
        if i < len(files_to_download):
            sleep_time = random.uniform(1.0, 3.0)
            print(f"  -> 暂停 {sleep_time:.2f} 秒")
            time.sleep(sleep_time)

    # 保存进度
    save_progress(progress_file, downloaded_files, failed_files)
    
    # 显示统计信息
    print(f"\n=== 下载完成统计 ===")
    print(f"本次成功下载: {success_count} 个文件")
    print(f"本次下载失败: {fail_count} 个文件")
    print(f"总计已下载: {len(downloaded_files)} 个文件")
    print(f"总计失败: {len(failed_files)} 个文件")
    print(f"进度文件: {progress_file}")
    
    if failed_files:
        print(f"\n失败的文件列表:")
        for failed_file in sorted(failed_files):
            print(f"  - {failed_file}")
        print(f"\n要重试失败的文件，请设置 retry_failed = True 重新运行")