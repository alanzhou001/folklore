#!/usr/bin/env python3
"""Web scraper entry point for folklore project"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.core.scraper import process_and_download_from_txt_with_progress
from src.utils.config import Config

if __name__ == "__main__":
    print("--- 开始执行爬虫任务 ---")
    
    # 配置参数
    TXT_FILE = Config.SOURCE_URLS_FILE
    RETRY_FAILED = False  # 设为True重试失败的文件
    
    process_and_download_from_txt_with_progress(
        txt_file_path=TXT_FILE,
        retry_failed=RETRY_FAILED
    )
    
    print("--- 爬虫任务已完成 ---")