import sqlite3
import os
import re
import datetime
from bs4 import BeautifulSoup
from typing import Optional
from ..utils.config import Config

def log_error(filename: str, reason: str, log_file: str = None):
    """将解析错误记录到日志文件"""
    log_file = log_file or Config.PARSING_LOG_FILE
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(f"{timestamp} - FILE: {filename} - REASON: {reason}\n")

def create_database(conn: sqlite3.Connection):
    """根据设计的结构创建数据库表"""
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON;")
    
    # 创建母题表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS motifs (
        motif_id TEXT PRIMARY KEY,
        title TEXT,
        summary TEXT,
        reference_codes TEXT
    )
    ''')
    
    # 创建地区表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS areas (
        area_id INTEGER PRIMARY KEY AUTOINCREMENT,
        area_name TEXT UNIQUE
    )
    ''')
    
    # 创建民族表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS ethnic_groups (
        group_id INTEGER PRIMARY KEY AUTOINCREMENT,
        group_name TEXT UNIQUE
    )
    ''')
    
    # 创建文献来源表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sources (
        source_id INTEGER PRIMARY KEY AUTOINCREMENT,
        citation TEXT UNIQUE
    )
    ''')
    
    # 创建变体表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS variants (
        variant_id INTEGER PRIMARY KEY AUTOINCREMENT,
        motif_id TEXT,
        area_id INTEGER,
        group_id INTEGER,
        narrative_text TEXT,
        FOREIGN KEY (motif_id) REFERENCES motifs (motif_id),
        FOREIGN KEY (area_id) REFERENCES areas (area_id),
        FOREIGN KEY (group_id) REFERENCES ethnic_groups (group_id)
    )
    ''')
    
    # 创建变体-文献连接表
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS variant_sources (
        variant_id INTEGER,
        source_id INTEGER,
        PRIMARY KEY (variant_id, source_id),
        FOREIGN KEY (variant_id) REFERENCES variants (variant_id),
        FOREIGN KEY (source_id) REFERENCES sources (source_id)
    )
    ''')

    conn.commit()
    print("数据库表结构检查/创建完毕.")

def get_or_create_id(cursor: sqlite3.Cursor, table_name: str, column_name: str, value: str) -> int:
    """辅助函数, 获取或创建地区/民族/文献的ID"""
    cursor.execute(f"SELECT {column_name}_id FROM {table_name} WHERE {column_name}_name = ?", (value,))
    result = cursor.fetchone()
    if result:
        return result[0]
    else:
        cursor.execute(f"INSERT INTO {table_name} ({column_name}_name) VALUES (?)", (value,))
        return cursor.lastrowid

def parse_and_insert_file(conn: sqlite3.Connection, file_path: str, log_file: str = None):
    """解析单个HTML文件并将其内容插入数据库"""
    cursor = conn.cursor()
    filename = os.path.basename(file_path)
    print(f"\n--- 正在处理文件: {filename} ---")

    try:
        with open(file_path, 'r', encoding='UTF-8') as f:
            soup = BeautifulSoup(f.read(), 'lxml')
    except Exception as e:
        reason = f"无法读取或解析文件. 原因: {e}"
        print(f"  -> 错误: {reason}")
        log_error(filename, reason, log_file)
        return

    main_div = soup.find('div', id='main')
    if not main_div:
        reason = "在文件中未找到 <div id='main'>."
        print(f"  -> 警告: {reason}")
        log_error(filename, reason, log_file)
        return

    # 解析并插入母题核心信息
    p_lin = main_div.find('p', class_='NormalLin')
    if p_lin:
        text = p_lin.get_text(strip=True)
        parts = text.split('.', 1)

        if len(parts) < 2:
            reason = f"无法从文本 '{text}' 中分离出母题ID."
            print(f"  -> 警告: {reason}")
            log_error(filename, reason, log_file)
            return

        motif_id = parts[0].strip()
        rest_of_text = parts[1].strip()

        # 在剩余文本中查找关联编码的开始位置
        code_match = re.search(r'(\s*[\(.]\..*)', rest_of_text)
        
        if code_match and code_match.start() > 0:
            code_start_index = code_match.start()
            title = rest_of_text[:code_start_index].strip().rstrip('.')
            ref_codes = rest_of_text[code_start_index:].strip()
        else:
            title = rest_of_text.strip().rstrip('.')
            ref_codes = ''

        if not motif_id or not title:
            reason = f"解析后得到空的母题ID或标题. 原始文本: '{text}'"
            print(f"  -> 警告: {reason}")
            log_error(filename, reason, log_file)
            return
            
        p_lis = main_div.find('p', class_='NormalLis')
        summary = p_lis.get_text(strip=True) if p_lis else ''
        
        cursor.execute("INSERT OR IGNORE INTO motifs (motif_id, title, summary, reference_codes) VALUES (?, ?, ?, ?)",
                       (motif_id, title, summary, ref_codes))
        print(f"  -> 已解析母题: {motif_id} - {title}")
    else:
        reason = "未找到 class='NormalLin' 的段落."
        print(f"  -> 警告: {reason}")
        log_error(filename, reason, log_file)
        return
        
    # 解析并插入变体信息
    current_area_id = None
    all_paragraphs = main_div.find_all('p', class_='NormalMai')

    for p_tag in all_paragraphs:
        b_tag = p_tag.find('b')
        if b_tag:
            area_name = b_tag.get_text(strip=True)
            current_area_id = get_or_create_id(cursor, 'areas', 'area', area_name)
            print(f"    - 进入区域: {area_name} (ID: {current_area_id})")

        u_tag = p_tag.find('u')
        if u_tag and current_area_id:
            group_name = u_tag.get_text(strip=True)
            group_id = get_or_create_id(cursor, 'ethnic_groups', 'group', group_name)
            narrative_text = p_tag.get_text(strip=False)

            cursor.execute("INSERT INTO variants (motif_id, area_id, group_id, narrative_text) VALUES (?, ?, ?, ?)",
                           (motif_id, current_area_id, group_id, narrative_text))
            variant_id = cursor.lastrowid
            print(f"      - 插入变体: {group_name} (Variant ID: {variant_id})")

            citations = re.findall(r'\[(.*?)\]', narrative_text)
            for cit in citations:
                clean_cit = ' '.join(cit.split())
                cursor.execute("SELECT source_id FROM sources WHERE citation = ?", (clean_cit,))
                res = cursor.fetchone()
                if res:
                    source_id = res[0]
                else:
                    cursor.execute("INSERT INTO sources (citation) VALUES (?)", (clean_cit,))
                    source_id = cursor.lastrowid
                
                cursor.execute("INSERT OR IGNORE INTO variant_sources (variant_id, source_id) VALUES (?, ?)",
                               (variant_id, source_id))
    
    conn.commit()

def process_html_directory(html_dir: str = None, db_file: str = None, log_file: str = None):
    """处理HTML目录中的所有文件"""
    html_dir = html_dir or Config.DOWNLOAD_DIR
    db_file = db_file or Config.DB_PATH
    log_file = log_file or Config.PARSING_LOG_FILE
    
    if not os.path.isdir(html_dir):
        print(f"错误: 目录 '{html_dir}' 不存在. 请确保爬取的HTML文件在该目录中.")
        return
    
    with open(log_file, 'a', encoding='utf-8') as f:
        f.write(f"\n--- New Run Started at {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    
    conn = sqlite3.connect(db_file)
    create_database(conn)
    
    for filename in sorted(os.listdir(html_dir)):
        if filename.endswith('.html'):
            file_path = os.path.join(html_dir, filename)
            parse_and_insert_file(conn, file_path, log_file)
    
    conn.close()
    print(f"\n✅ 所有文件处理完毕. 数据已保存到 '{db_file}'.")
    print(f"👉 如果有解析错误, 请查看日志文件: '{log_file}'.")