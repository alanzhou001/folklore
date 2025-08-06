import json
import os
from collections import defaultdict, Counter
from ..utils.config import Config

def analyze_translation_log(log_file: str = None):
    """分析翻译日志文件，统计非成功状态的条目（自动去重，保留最新记录）"""
    log_file = log_file or Config.TRANSLATION_LOG_FILE
    
    if not os.path.exists(log_file):
        print(f"日志文件 {log_file} 不存在，无法分析。")
        return None

    # 去重相关变量 - 使用字典存储每个条目的最新状态
    all_entries = {}  # key: "table-id_val-source_col", value: log_entry
    duplicate_count = 0
    original_line_count = 0

    print(f"正在分析日志文件: {log_file} (自动去重)")
    print("=" * 60)

    try:
        with open(log_file, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                original_line_count = line_num
                try:
                    log_entry = json.loads(line.strip())
                    log_entry['_line_num'] = line_num
                    
                    # 生成唯一键进行去重
                    unique_key = f"{log_entry.get('table', '')}-{log_entry.get('id_val', '')}-{log_entry.get('source_col', '')}"
                    
                    if unique_key in all_entries:
                        # 比较时间戳，保留最新的记录
                        current_time = log_entry.get('timestamp', '')
                        existing_time = all_entries[unique_key].get('timestamp', '')
                        
                        if current_time > existing_time:
                            duplicate_count += 1
                            all_entries[unique_key] = log_entry
                        else:
                            duplicate_count += 1
                    else:
                        all_entries[unique_key] = log_entry

                except json.JSONDecodeError:
                    print(f"警告: 第 {line_num} 行包含无效的JSON格式")
                    continue

    except Exception as e:
        print(f"读取日志文件时出错: {e}")
        return None

    # 处理去重后的数据
    total_entries = len(all_entries)
    status_count = Counter()
    failed_entries = []
    non_success_by_table = defaultdict(list)

    print(f"📋 原始日志条目数: {original_line_count}")
    print(f"🔄 发现重复条目: {duplicate_count} 条")
    print(f"📊 去重后条目数: {total_entries}")
    
    # 统计去重后的数据
    for unique_key, log_entry in all_entries.items():
        status = log_entry.get("status", "UNKNOWN")
        status_count[status] += 1
        
        # 收集非成功状态的条目
        if status != "SUCCESS":
            entry_info = {
                "line_num": log_entry.get('_line_num', 0),
                "table": log_entry.get("table", ""),
                "id_val": log_entry.get("id_val", ""),
                "source_col": log_entry.get("source_col", ""),
                "status": status,
                "error_msg": log_entry.get("error_msg", ""),
                "timestamp": log_entry.get("timestamp", ""),
                "original_text_length": len(log_entry.get("original_text", ""))
            }
            failed_entries.append(entry_info)
            non_success_by_table[log_entry.get("table", "UNKNOWN")].append(entry_info)

    # 输出统计结果
    print(f"✅ 成功翻译: {status_count['SUCCESS']}")
    print(f"❌ 非成功条目: {total_entries - status_count['SUCCESS']}")
    print()

    print("📈 去重后状态统计:")
    for status, count in status_count.most_common():
        percentage = (count / total_entries * 100) if total_entries > 0 else 0
        status_icon = "✅" if status == "SUCCESS" else "❌"
        print(f"  {status_icon} {status}: {count} ({percentage:.1f}%)")
    print()

    if failed_entries:
        print("🔍 去重后非成功条目详情:")
        print("-" * 60)

        # 按表分组显示
        for table, entries in non_success_by_table.items():
            print(f"\n📋 表: {table} ({len(entries)} 条)")

            # 统计该表的状态分布
            table_status_count = Counter(entry['status'] for entry in entries)
            for status, count in table_status_count.items():
                print(f"   • {status}: {count} 条")

            # 显示前5个失败条目的详情
            print(f"   前5个失败条目:")
            for i, entry in enumerate(entries[:5]):
                print(f"     {i+1}. ID: {entry['id_val']}, 列: {entry['source_col']}")
                print(f"        状态: {entry['status']}")
                if entry['error_msg']:
                    print(f"        错误: {entry['error_msg'][:100]}...")
                print(f"        文本长度: {entry['original_text_length']} 字符")
                print(f"        时间: {entry['timestamp']}")
                print(f"        原始行号: {entry['line_num']}")
                print()

    # 生成重试建议
    print("💡 建议:")
    failed_count = status_count.get('FAILED', 0)
    skipped_api_fail_count = status_count.get('SKIPPED_API_FAIL', 0)

    if failed_count > 0:
        print(f"  • 有 {failed_count} 条 FAILED 状态的记录，建议重试")

    if skipped_api_fail_count > 0:
        print(f"  • 有 {skipped_api_fail_count} 条 SKIPPED_API_FAIL 状态的记录，建议重试")

    too_large_count = status_count.get('SKIPPED_TOO_LARGE', 0)
    if too_large_count > 0:
        print(f"  • 有 {too_large_count} 条 SKIPPED_TOO_LARGE 状态的记录，这些文本过长无法翻译")

    if duplicate_count > 0:
        print(f"  • 发现 {duplicate_count} 条重复记录已被自动去重处理")

    print("日志分析完成（已去重）。")

    return {
        'total_entries': total_entries,
        'status_count': dict(status_count),
        'failed_entries': failed_entries,
        'non_success_by_table': dict(non_success_by_table),
        'duplicate_count': duplicate_count,
        'original_line_count': original_line_count
    }

def generate_retry_list(log_file: str = None, output_file: str = "logs/retry_list.txt"):
    """生成需要重试的条目列表"""
    log_file = log_file or Config.TRANSLATION_LOG_FILE
    retry_statuses = {'FAILED', 'SKIPPED_API_FAIL'}
    retry_entries = []
    
    if not os.path.exists(log_file):
        print(f"日志文件 {log_file} 不存在")
        return
    
    with open(log_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                log_entry = json.loads(line.strip())
                if log_entry.get("status") in retry_statuses:
                    retry_entries.append(f"{log_entry['table']}-{log_entry['id_val']}-{log_entry['source_col']}")
            except json.JSONDecodeError:
                continue
    
    if retry_entries:
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        with open(output_file, 'w', encoding='utf-8') as f:
            for entry in retry_entries:
                f.write(entry + '\n')
        print(f"📝 已生成重试列表文件: {output_file} ({len(retry_entries)} 条)")
    else:
        print("✅ 没有需要重试的条目")