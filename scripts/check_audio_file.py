#!/usr/bin/env python3
"""测试 OSS 上传的音频文件

此脚本用于验证上传到 OSS 的音频文件是否有内容。
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src._infrastructure.storage.oss import get_oss_storage


def check_audio_file(storage_key: str):
    """检查 OSS 上的音频文件"""
    storage = get_oss_storage()
    if not storage:
        print("❌ OSS 存储未配置")
        return

    print(f"检查文件: {storage_key}")

    # 检查文件是否存在
    if not storage.exists(storage_key):
        print("❌ 文件不存在")
        return

    print("✅ 文件存在")

    # 获取文件内容
    try:
        data = storage.get_object(storage_key)
        print(f"✅ 文件大小: {len(data)} bytes")

        if len(data) == 0:
            print("❌ 文件为空！")
        else:
            print("✅ 文件有内容")

            # 检查文件头（魔数）
            if len(data) >= 4:
                magic = data[:4].hex()
                print(f"文件头（魔数）: {magic}")

                # 常见音频格式的魔数
                formats = {
                    '52494646': 'WAV (RIFF)',
                    '494433': 'MP3 (ID3)',
                    'fffb': 'MP3',
                    '1a45dfa3': 'WebM/MKV',
                    '664c6143': 'FLAC',
                }

                for magic_bytes, format_name in formats.items():
                    if magic.startswith(magic_bytes.lower()):
                        print(f"✅ 检测到格式: {format_name}")
                        break
                else:
                    print(f"⚠️  未识别的格式")

    except Exception as e:
        print(f"❌ 读取文件失败: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python scripts/check_audio_file.py <storage_key>")
        print("示例: python scripts/check_audio_file.py 1/abc123.webm")
        sys.exit(1)

    storage_key = sys.argv[1]
    check_audio_file(storage_key)
