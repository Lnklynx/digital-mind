#!/usr/bin/env python3
"""Qwen3 ASR 模型测试脚本"""
import asyncio
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import dashscope
from src._infrastructure.config import get_settings


async def test_qwen3_asr():
    """测试 Qwen3 ASR 模型"""
    settings = get_settings()

    # 使用测试音频 URL
    test_audio_url = "https://dashscope.oss-cn-beijing.aliyuncs.com/audios/welcome.mp3"

    print(f"测试模型: qwen3-asr-flash")
    print(f"测试音频: {test_audio_url}\n")

    # 构建消息
    messages = [
        {
            "role": "system",
            "content": [{"text": ""}]
        },
        {
            "role": "user",
            "content": [{"audio": test_audio_url}]
        }
    ]

    try:
        # 调用 API
        response = dashscope.MultiModalConversation.call(
            api_key=settings.qwen_api_key,
            model="qwen3-asr-flash",
            messages=messages,
            result_format="message",
            asr_options={
                "enable_lid": True,
                "enable_itn": False
            }
        )

        print(f"状态码: {response.status_code}")

        if response.status_code == 200:
            # 提取识别结果
            choices = response.output.get('choices', [])
            if choices:
                message = choices[0].get('message', {})
                content = message.get('content', [])
                for item in content:
                    if isinstance(item, dict) and 'text' in item:
                        print(f"✓ 识别成功: {item['text']}")
                        return True
        else:
            print(f"✗ 识别失败: {response.message}")
            return False

    except Exception as e:
        print(f"✗ 错误: {e}")
        return False


async def test_with_custom_audio(audio_url: str):
    """测试自定义音频 URL"""
    settings = get_settings()

    print(f"\n测试自定义音频: {audio_url}\n")

    messages = [
        {
            "role": "system",
            "content": [{"text": ""}]
        },
        {
            "role": "user",
            "content": [{"audio": audio_url}]
        }
    ]

    try:
        response = dashscope.MultiModalConversation.call(
            api_key=settings.qwen_api_key,
            model="qwen3-asr-flash",
            messages=messages,
            result_format="message",
            asr_options={
                "enable_lid": True,
                "language": "zh"  # 指定语言
            }
        )

        if response.status_code == 200:
            choices = response.output.get('choices', [])
            if choices:
                message = choices[0].get('message', {})
                content = message.get('content', [])
                for item in content:
                    if isinstance(item, dict) and 'text' in item:
                        print(f"✓ 识别结果: {item['text']}")
                        return True
        else:
            print(f"✗ 识别失败: {response.message}")
            return False

    except Exception as e:
        print(f"✗ 错误: {e}")
        return False


async def main():
    """运行测试"""
    print("=" * 60)
    print("Qwen3 ASR 模型测试")
    print("=" * 60)

    # 测试 1: 官方示例音频
    print("\n【测试 1】使用官方示例音频")
    test1 = await test_qwen3_asr()

    # 测试 2: 自定义音频（如果提供了的话）
    custom_url = os.getenv("TEST_AUDIO_URL")
    if custom_url:
        print("\n【测试 2】使用自定义音频")
        test2 = await test_with_custom_audio(custom_url)
    else:
        print("\n【测试 2】跳过（未提供自定义音频 URL）")
        print("提示：设置 TEST_AUDIO_URL 环境变量可测试自定义音频")
        test2 = True

    print("\n" + "=" * 60)
    if test1 and test2:
        print("✓ 所有测试通过")
    else:
        print("✗ 部分测试失败")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
