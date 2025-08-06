import os
from typing import List

class Config:
    # Database settings
    DB_PATH = os.getenv('DB_PATH', 'data/folklore.db')
    
    # Web scraping settings
    BASE_URL = "https://www.ruthenia.ru/folklore/berezkin/"
    DOWNLOAD_DIR = os.getenv('DOWNLOAD_DIR', 'data/downloads')
    SOURCE_URLS_FILE = os.getenv('SOURCE_URLS_FILE', 'data/source_urls.txt')
    
    # Progress and logging
    PROGRESS_FILE = 'logs/download_progress.json'
    PARSING_LOG_FILE = 'logs/parsing_errors.log'
    TRANSLATION_LOG_FILE = 'logs/translation_log.jsonl'
    GENERAL_LOG_FILE = 'logs/program_activity.log'
    
    # Translation settings
    DEEPL_API_KEYS = os.getenv('DEEPL_API_KEYS', '').split(',') if os.getenv('DEEPL_API_KEYS') else []
    COMMIT_BATCH_SIZE = int(os.getenv('COMMIT_BATCH_SIZE', '50'))
    RETRY_DELAY_SECONDS = int(os.getenv('RETRY_DELAY_SECONDS', '2'))
    MAX_RETRIES_PER_KEY = int(os.getenv('MAX_RETRIES_PER_KEY', '3'))
    
    # Email settings
    SENDER_EMAIL = os.getenv('SENDER_EMAIL', '')
    SENDER_AUTH_CODE = os.getenv('SENDER_AUTH_CODE', '')
    RECEIVER_EMAIL = os.getenv('RECEIVER_EMAIL', '')
    SMTP_SERVER = os.getenv('SMTP_SERVER', 'smtp.qq.com')
    SMTP_PORT = int(os.getenv('SMTP_PORT', '587'))
    
    # Download settings
    SAVE_INTERVAL = int(os.getenv('SAVE_INTERVAL', '10'))
    REQUEST_TIMEOUT = int(os.getenv('REQUEST_TIMEOUT', '30'))
    MAX_RETRIES = int(os.getenv('MAX_RETRIES', '3'))
    RETRY_DELAY = int(os.getenv('RETRY_DELAY', '5'))