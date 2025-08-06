#!/usr/bin/env python3
"""Main entry point for folklore project"""

import argparse
from src.core.scraper import process_and_download_from_txt_with_progress
from src.core.database import process_html_directory
from src.analysis.log_analyzer import analyze_translation_log

def main():
    parser = argparse.ArgumentParser(description='Folklore research project management tool')
    parser.add_argument('command', choices=['scrape', 'process', 'analyze'], 
                       help='Command to execute')
    parser.add_argument('--retry-failed', action='store_true', 
                       help='Retry failed downloads (scrape command)')
    
    args = parser.parse_args()
    
    if args.command == 'scrape':
        print("--- 开始执行爬虫任务 ---")
        process_and_download_from_txt_with_progress(
            txt_file_path='data/source_urls.txt',
            retry_failed=args.retry_failed
        )
        print("--- 爬虫任务已完成 ---")
        
    elif args.command == 'process':
        print("--- 开始数据库处理任务 ---")
        process_html_directory()
        print("--- 数据库处理任务已完成 ---")
        
    elif args.command == 'analyze':
        print("--- 开始日志分析任务 ---")
        analyze_translation_log()
        print("--- 日志分析任务已完成 ---")

if __name__ == "__main__":
    main()
