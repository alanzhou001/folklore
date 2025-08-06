import sqlite3
import deepl
import time
import logging
import json
import os
import shutil
from collections import deque
import datetime
import smtplib
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr
import traceback
# 导入 DeepL 库中所有相关的异常类
from deepl import exceptions as deepl_exc

# --- 配置 ---
# DeepL API Pro 密钥池
# 当一个密钥的配额耗尽或请求速率过快时，程序会自动切换到下一个密钥。
DEEPL_API_KEYS = ["fe459fb6-600c-4e13-a44e-68b58270ef96", 
                  "59cc2ce3-c807-4c43-8842-b9a45fcac7e0", 
                  "14d492b7-ba13-4415-a1e6-017c632b7f2d", 
                  "477a5fd8-1d27-4c85-bb92-4937edff147c", 
                  "cab030cc-bc89-4575-8fed-720b2f2ef487", 
                  "f6221be2-233b-4e03-a925-6c18550dc3a8", 
                  "ecf53a92-5a1e-4ea3-bf72-1c4e076f3b67", 
                  "2eb60f80-e935-4c16-9e21-1cf2473cded1"] # DeepL API 密钥列表

DB_PATH = "folklore.db"             # SQLite 数据库路径
LOG_FILE = "translation_log.jsonl"  # 用于记录翻译状态（JSON Lines 格式，用于断点续传）
GENERAL_LOG_FILE = "program_activity.log" # 用于记录程序的通用活动日志
COMMIT_BATCH_SIZE = 50              # 每翻译多少条记录提交一次数据库
RETRY_DELAY_SECONDS = 2             # 因瞬时错误（如速率限制）而重试时的等待时间（秒）
MAX_RETRIES_PER_KEY = 3             # 每个密钥因瞬时错误而重试的最大次数


# --- 邮件配置 ---
# 注意：请确保这些变量在实际运行环境中是安全的，不要直接硬编码到公开的代码库中。
# 建议使用环境变量或配置文件来管理敏感信息。
MY_SENDER_EMAIL = "3101241412@qq.com"
MY_SENDER_AUTH_CODE = "eguskpwvwbordeie" # 你的QQ邮箱授权码，不是登录密码
MY_RECEIVER_EMAIL = "3101241412@qq.com" # 可以是同一个邮箱，也可以是其他邮箱

SMTP_SERVER = "smtp.qq.com"
SMTP_PORT = 587 # QQ邮箱推荐使用 587 端口配合 STARTTLS 加密

# --- 全局变量 ---
# 用于管理 DeepL API 密钥池的队列
api_key_queue = deque(DEEPL_API_KEYS)
current_translator = None
current_api_key = None

# --- 日志配置 ---
# 配置根 logger，将日志输出到控制台和通用活动日志文件
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__) # 获取当前模块的 logger

# 为通用活动日志创建一个单独的 FileHandler
general_file_handler = logging.FileHandler(GENERAL_LOG_FILE)
general_file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logger.addHandler(general_file_handler)

def send_email_notification(subject, body, sender_email, sender_password, receiver_email, smtp_server, smtp_port):
    # 定义一个发件人昵称
    sender_display_name = "Python Script Notifier" # 使用英文昵称，最稳健
    # formataddr 会自动处理中文昵称的编码，生成符合 RFC 规范的 From 头部

    msg = MIMEText(body, 'plain', 'utf-8')
    # 使用 formataddr 来生成 'From' 头部
    # formataddr 会返回一个适合直接赋值给 msg['From'] 的字符串，且包含正确的编码（如果需要）
    msg['From'] = formataddr((sender_display_name, sender_email))
    
    msg['To'] = Header(receiver_email, 'utf-8')
    msg['Subject'] = Header(subject, 'utf-8')

    try:
        if smtp_port == 465:
            smtp_obj = smtplib.SMTP_SSL(smtp_server, smtp_port)
        else:
            smtp_obj = smtplib.SMTP(smtp_server, smtp_port)
            smtp_obj.starttls() # 开启TLS加密

        smtp_obj.login(sender_email, sender_password)
        smtp_obj.sendmail(sender_email, [receiver_email], msg.as_string())
        print("邮件发送成功")
    except smtplib.SMTPException as e:
        print(f"Error: 无法发送邮件 - {e}")
        print(traceback.format_exc())
    except Exception as e:
        print(f"一个意外错误发生在邮件发送函数中: {e}")
        print(traceback.format_exc())

# --- 辅助函数：切换 DeepL 密钥 ---
def get_next_translator():
    global current_translator, current_api_key, api_key_queue

    if not api_key_queue:
        logger.critical("所有 DeepL API 密钥配额已耗尽或已尝试。程序将终止。")
        raise Exception("所有 DeepL API 密钥配额已耗尽。")

    current_api_key = api_key_queue.popleft() # 从队列中取出下一个密钥
    current_translator = deepl.Translator(current_api_key)
    logger.info(f"已切换到新的 DeepL API 密钥: {current_api_key[:8]}...") # 只显示前8位以保护隐私
    return current_translator

# --- 初始化翻译器（首次获取） ---
try:
    current_translator = get_next_translator()
except Exception as e:
    logger.critical(f"初始化 DeepL 翻译器失败: {e}")
    # 在程序启动时如果无法初始化翻译器，也发送邮件通知
    error_message = f"没有可用的 DeepL API 密钥，程序无法启动。请检查 DEEPL_API_KEYS 配置。错误详情: {e}"
    send_email_notification(
        "程序启动失败通知",
        error_message,
        MY_SENDER_EMAIL,
        MY_SENDER_AUTH_CODE,
        MY_RECEIVER_EMAIL,
        SMTP_SERVER,
        SMTP_PORT
    )
    exit(error_message)


# --- 翻译函数 ---
def translate_text(text, source_lang="RU", target_lang="EN-US"):
    if not text or not text.strip():
        return ''

    retries = 0
    while retries < MAX_RETRIES_PER_KEY:
        try:
            result = current_translator.translate_text(
                text, source_lang=source_lang, target_lang=target_lang, tag_handling="html"
            )
            return result.text
        # --- 针对 DeepL 库抛出的具体异常进行捕获 ---
        except (deepl_exc.QuotaExceededException, deepl_exc.TooManyRequestsException) as e:
            # 捕获配额超限和请求过多的异常
            logger.warning(f"DeepL API 密钥 ({current_api_key[:8]}...) 配额可能已耗尽或请求速率过快。尝试切换密钥...")
            try:
                get_next_translator() # 尝试切换到下一个密钥
                retries = 0 # 切换密钥后重置重试计数
                time.sleep(RETRY_DELAY_SECONDS) # 切换后稍作等待
                continue # 重新尝试翻译
            except Exception as switch_e:
                logger.critical(f"切换 DeepL API 密钥失败: {switch_e}. 终止程序。")
                raise switch_e # 如果没有更多密钥，向上抛出，终止程序
        except deepl_exc.DeepLException as e: # 捕获 DeepL 的通用基类错误
            # 检查 HTTP 状态码来判断是否是 Payload Too Large (413) 错误
            if e.http_status_code == 413:
                logger.error(f"DeepL API 错误 (413 Payload Too Large): 文本过长，已跳过。错误详情: {e}")
                return "__PAYLOAD_TOO_LARGE__" # 返回特殊标记
            else:
                logger.error(f"DeepL API 翻译失败 (其他 DeepL 错误): {e}")
                retries += 1
                time.sleep(RETRY_DELAY_SECONDS)
        # --- 捕获其他未知异常 ---
        except Exception as e:
            logger.error(f"未知翻译错误: {e}")
            retries += 1
            time.sleep(RETRY_DELAY_SECONDS)
    logger.error(f"多次重试 DeepL API 翻译失败，跳过此条目。")
    return ''

# --- 数据库操作辅助函数 ---
def check_db_integrity(db_path):
    """
    检查 SQLite 数据库文件的完整性。
    """
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("PRAGMA integrity_check;")
        result = cursor.fetchone()
        if result and result[0] == 'ok':
            logger.info("数据库完整性检查通过。")
            return True
        else:
            logger.error(f"警告：数据库可能存在问题。完整性检查结果: {result}")
            print(f"警告：数据库 '{db_path}' 可能已损坏。完整性检查结果: {result}")
            print("请尝试修复数据库（如从备份恢复或使用SQLite工具）。程序将继续，但可能会遇到错误。")
            return False
    except sqlite3.Error as e:
        logger.critical(f"检查数据库完整性时出错或数据库已被锁定: {e}")
        print(f"严重错误：无法检查数据库完整性或数据库已被锁定: {e}")
        print("请确保没有其他程序正在访问数据库，并尝试删除 '.journal', '-wal', '-shm' 文件，或重启电脑。")
        return False
    finally:
        if conn:
            conn.close()

def create_db_backup(db_path):
    """
    创建数据库文件的带时间戳的备份。
    """
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_filename = f"{db_path}_backup_{timestamp}.db"
    try:
        shutil.copyfile(db_path, backup_filename)
        logger.info(f"数据库备份已创建: {backup_filename}")
        print(f"数据库备份已创建: {backup_filename}")
    except Exception as e:
        logger.error(f"创建数据库备份失败: {e}")
        print(f"警告：创建数据库备份失败: {e}")

# --- 日志恢复与记录 ---
# 全局集合，用于存储已处理（成功或已跳过且无需重试）的 ID
processed_ids = set()

def load_processed_ids():
    """
    从日志文件中加载已处理的条目 ID，用于实现断点续传。
    """
    if not os.path.exists(LOG_FILE):
        return

    with open(LOG_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                log_entry = json.loads(line)
                # 只有这些状态的ID才跳过，FAILED表示需要重试
                if log_entry.get("status") in ["SUCCESS", "SKIPPED_TOO_LARGE", "SKIPPED_API_FAIL", "SKIPPED_EMPTY"]:
                    processed_ids.add(f"{log_entry['table']}-{log_entry['id_val']}-{log_entry['source_col']}")
            except json.JSONDecodeError:
                # 这里的警告会输出到控制台和 GENERAL_LOG_FILE，不再输出到 LOG_FILE
                logger.warning(f"跳过日志文件中无效的JSON行: {line.strip()}")

def log_translation_status(table, id_val, source_col, status, original_text="", translated_text="", error_msg=""):
    """
    记录翻译条目的状态到 JSON Lines 日志文件。
    """
    log_entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "table": table,
        "id_val": id_val,
        "source_col": source_col,
        "status": status, # "SUCCESS", "FAILED", "SKIPPED_TOO_LARGE", "SKIPPED_API_FAIL", "SKIPPED_EMPTY"
        "original_text": original_text,
        "translated_text": translated_text,
        "error_msg": error_msg
    }
    # 确保只将 JSON 格式的翻译状态写入 LOG_FILE
    with open(LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')


# --- 处理数据库表 ---
def translate_column(conn, table, id_column, text_column, translated_column):
    """
    遍历指定表的列，进行翻译并更新数据库。
    """
    cursor = conn.cursor()
    logger.info(f"正在处理表 `{table}` 的列 `{text_column}`，仅翻译未完成的记录...")

    # 确保目标翻译列存在
    try:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {translated_column} TEXT")
    except sqlite3.OperationalError:
        pass  # 如果列已存在，忽略

    # 查询所有未翻译或之前翻译失败的行
    cursor.execute(f"""
        SELECT {id_column}, {text_column}
        FROM {table}
        WHERE {translated_column} IS NULL OR {translated_column} = ''
    """)
    rows = cursor.fetchall()

    initial_rows_count = len(rows)
    logger.info(f"待翻译条目数：{initial_rows_count}")
    print(f"待翻译条目数：{initial_rows_count}")

    current_translated_count = 0
    for row_id, text in rows:
        unique_id = f"{table}-{row_id}-{text_column}"
        # 检查是否已在日志中记录为已处理（成功或某些跳过状态）
        if unique_id in processed_ids:
            logger.info(f"跳过 [{table} - {row_id}] (已在日志中记录为已处理)")
            continue

        if not text or not text.strip():
            log_translation_status(table, row_id, text_column, "SKIPPED_EMPTY", original_text=text)
            logger.info(f"跳过 [{table} - {row_id}] (原始文本为空)")
            continue

        translated = ''
        status = "FAILED" # 默认状态为失败，只有明确成功才更新为 SUCCESS
        error_info = ""

        try:
            translated = translate_text(text)

            if translated == "__PAYLOAD_TOO_LARGE__":
                status = "SKIPPED_TOO_LARGE"
                error_info = "请求体过大，DeepL API 拒绝翻译。"
                logger.error(f"❌ [{table} - {row_id}] 翻译失败，已跳过。原因: {error_info}")
                log_translation_status(table, row_id, text_column, status, original_text=text, error_msg=error_info)
                # 针对跳过的条目，不更新数据库中的翻译列，保持为 NULL
            elif translated: # 成功翻译并获得译文
                status = "SUCCESS"
                logger.info(f"✅ [{table} - {row_id}] 翻译完成")
                log_translation_status(table, row_id, text_column, status, original_text=text, translated_text=translated)
                cursor.execute(f"""
                    UPDATE {table}
                    SET {translated_column} = ?
                    WHERE {id_column} = ?
                """, (translated, row_id))
                current_translated_count += 1
                if current_translated_count % COMMIT_BATCH_SIZE == 0:
                    conn.commit()
                    logger.info(f"--- 💡 批量提交 {current_translated_count} 条记录到 `{table}` ---")
                    print(f"--- 💡 批量提交 {current_translated_count} 条记录到 `{table}` ---")
            else: # translated 为空字符串，表示多次重试后 DeepL API 仍失败
                status = "SKIPPED_API_FAIL"
                error_info = "DeepL API 翻译多次失败，已跳过。"
                logger.warning(f"❌ [{table} - {row_id}] 翻译失败，已跳过。原因: {error_info}")
                log_translation_status(table, row_id, text_column, status, original_text=text, error_msg=error_info)

        except Exception as e: # 捕获其他任何意外错误
            status = "FAILED" # 真正需要关注的失败，可能需要手动介入
            error_info = str(e)
            logger.critical(f"❌ [{table} - {row_id}] 翻译失败。原因: {error_info}", exc_info=True) # 记录详细堆栈
            log_translation_status(table, row_id, text_column, status, original_text=text, error_msg=error_info)
            # 遇到严重错误时，向上抛出异常，让主程序捕获并安全退出
            raise

    conn.commit() # 确保处理完所有行后提交剩余更改
    logger.info(f"表 `{table}` 处理完毕。所有剩余更改已提交。")
    print(f"表 `{table}` 处理完毕。")

# --- 主程序 ---
def main():
    print("--- 启动 DeepL 数据库翻译程序 ---")
    logger.info("--- 启动 DeepL 数据库翻译程序 ---")

    conn = None # 初始化 conn 为 None
    try:
        # 在程序启动时进行数据库完整性检查
        db_ok = check_db_integrity(DB_PATH)
        if not db_ok:
            print("\n!!! 警告：数据库完整性有问题。强烈建议在继续前修复数据库或使用备份。")
            print("如果继续，可能会丢失数据或遇到更多错误。")
            # 如果需要强制用户确认，可以取消注释下面一行
            # input("按 Enter 键继续，或按 Ctrl+C 退出...")

        # 每次运行都创建一个新的数据库备份
        create_db_backup(DB_PATH)

        # 加载已处理的ID，实现断点续传
        load_processed_ids()

        conn = sqlite3.connect(DB_PATH)
        # 启用 WAL 模式，提高并发性和崩溃恢复能力
        # 确保在连接后立即执行，且只执行一次
        conn.execute("PRAGMA journal_mode=WAL;")
        logger.info("已启用 PRAGMA journal_mode=WAL;")

        jobs = [
            ("motifs", "motif_id", "title", "title_en"),
            ("motifs", "motif_id", "summary", "summary_en"),
            ("areas", "area_id", "area_name", "area_name_en"),
            ("ethnic_groups", "group_id", "group_name", "group_name_en"),
            ("sources", "source_id", "citation", "citation_en"),
            ("variants", "variant_id", "narrative_text", "narrative_text_en"),
        ]

        for table, id_col, source_col, target_col in jobs:
            translate_column(conn, table, id_col, source_col, target_col)

        # --- 程序成功完成时发送邮件通知 ---
        success_subject = "DeepL 数据库翻译程序：运行成功"
        success_body = "所有 DeepL 数据库翻译任务已成功完成。"
        send_email_notification(
            success_subject,
            success_body,
            MY_SENDER_EMAIL,
            MY_SENDER_AUTH_CODE,
            MY_RECEIVER_EMAIL,
            SMTP_SERVER,
            SMTP_PORT
        )
        logger.info("程序成功完成，已发送成功通知邮件。")

    except KeyboardInterrupt:
        logger.warning("程序被用户中断 (Ctrl+C)。")
        print("\n程序被用户中断 (Ctrl+C)。正在保存已翻译数据...")
        if conn: # 确保 conn 不为 None 才尝试 commit
            conn.commit() # 在退出前尝试提交所有挂起的更改
            logger.info("所有已处理的更改已提交到数据库。")
            print("所有已处理的更改已提交到数据库。")
        # 用户中断不发送错误邮件，因为是主动行为
    except Exception as e:
        logger.critical(f"程序运行中发生未预料的严重错误: {e}", exc_info=True) # exc_info=True 打印堆栈信息
        print(f"\n程序运行中发生未预料的严重错误: {e}")
        if conn: # 确保 conn 不为 None 才尝试 commit
            conn.commit() # 遇到其他错误时也尝试提交
            logger.info("所有已处理的更改已提交到数据库。")
            print("所有已处理的更改已提交到数据库。")
        
        # --- 程序发生错误时发送邮件通知 ---
        error_subject = "DeepL 数据库翻译程序：运行错误"
        error_body = f"您的 DeepL 数据库翻译程序运行中断，发生错误：\n{e}\n\nTraceback:\n{traceback.format_exc()}"
        send_email_notification(
            error_subject,
            error_body,
            MY_SENDER_EMAIL,
            MY_SENDER_AUTH_CODE,
            MY_RECEIVER_EMAIL,
            SMTP_SERVER,
            SMTP_PORT
        )
        logger.error("程序运行中断，已发送错误通知邮件。")
    finally:
        if conn: # 确保 conn 不为 None 才关闭
            conn.close()
            logger.info("数据库连接已关闭。")
            print("数据库连接已关闭。")
        logger.info("--- DeepL 数据库翻译程序结束 ---")
        print("--- DeepL 数据库翻译程序结束 ---")

if __name__ == "__main__":
    main()