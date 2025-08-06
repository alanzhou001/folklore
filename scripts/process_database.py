#!/usr/bin/env python3
"""Database processing entry point for folklore project"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.core.database import process_html_directory

if __name__ == '__main__':
    print("--- 开始数据库处理任务 ---")
    
    process_html_directory()
    
    print("--- 数据库处理任务已完成 ---")