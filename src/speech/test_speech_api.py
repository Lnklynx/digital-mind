#!/usr/bin/env python3
"""语音识别 API 测试脚本"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.speech.application.speech_service import SpeechService


async def test_transcribe_from_url():
    """测试通过 URL 进行语音识别"""
    service = SpeechService()

    # 使用一个测试音频 URL（需要替换为实际的 URL）
    test_url = "https://aether-resource.oss-cn-hangzhou.aliyuncs.com/audio/test.wav"

    print(f"正在识别音频: {test_url}")

    try:
        result = await service.transcribe_from_url(test_url, language="zh")
        print(f"✓ 识别成功: {result.text}")
        return True
    except Exception as e:
        print(f"✗ 识别失败: {e}")
        return False


async def main():
    """运行测试"""
    print("=== 语音识别 API 测试 ===\n")

    # 测试: URL 识别
    print("测试: 通过 URL 识别")
    test_result = await test_transcribe_from_url()

    print("\n" + "=" * 50)
    print(f"测试完成: {'通过' if test_result else '失败'}")


if __name__ == "__main__":
    asyncio.run(main())
