"""
Voice 模块示例代码

用法:
1. 麦克风实时检测唤醒词: python -m examples.voice.mic_demo
2. 从音频文件检测: python -m examples.voice.file_demo
"""

import asyncio
import numpy as np
from src.speech.application.wakeword_service import WakeWordService
from src.speech.infrastructure.openwakeword_adapter import (
    OpenWakeWordAdapter,
    OpenWakeWordConfig,
)


async def test_from_microphone():
    """从麦克风实时检测唤醒词"""
    print("=" * 50)
    print("唤醒词检测测试 - 麦克风输入")
    print("唤醒词: hey_jarvis")
    print("按 Ctrl+C 退出")
    print("=" * 50)

    config = OpenWakeWordConfig(wakeword_models=["hey_jarvis"])
    adapter = OpenWakeWordAdapter(config)
    service = WakeWordService(adapter=adapter, keyword="hey_jarvis", threshold=0.5)

    try:
        import pyaudio

        p = pyaudio.PyAudio()
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=16000,
            input=True,
            frames_per_buffer=1280,
        )

        print("\n正在监听...请说 'hey_jarvis'")

        while True:
            data = stream.read(1280, exception_on_overflow=False)
            audio_frame = np.frombuffer(data, dtype=np.int16)

            result = service.detect(audio_frame)
            if result:
                print(f"\n✅ 唤醒成功!")
                print(f"   唤醒词: {result.keyword}")
                print(f"   置信度: {result.confidence:.3f}")
                print(f"   时间: {result.timestamp}")
                print("\n正在监听...")

    except ImportError:
        print("错误: 需要安装 pyaudio")
        print("运行: pip install pyaudio")
    except KeyboardInterrupt:
        print("\n\n测试结束")
    finally:
        service.close()


async def test_from_file(audio_path: str):
    """从音频文件检测唤醒词"""
    print(f"测试音频文件: {audio_path}")

    import wave

    with wave.open(audio_path, "rb") as wf:
        sample_rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
        audio_data = np.frombuffer(frames, dtype=np.int16)

        chunk_size = 1280
        total_chunks = len(audio_data) // chunk_size

        config = OpenWakeWordConfig(wakeword_models=["hey_jarvis"])
        adapter = OpenWakeWordAdapter(config)
        service = WakeWordService(adapter=adapter, keyword="hey_jarvis", threshold=0.5)

        print(f"音频采样率: {sample_rate}")
        print(f"总帧数: {len(audio_data)}")
        print(f"总chunk数: {total_chunks}")
        print("开始检测...\n")

        for i in range(total_chunks):
            start = i * chunk_size
            end = start + chunk_size
            chunk = audio_data[start:end]

            result = service.detect(chunk)
            if result:
                print(f"✅ 在 chunk {i} 检测到唤醒词: {result.keyword}")
                print(f"   置信度: {result.confidence:.3f}")
                break

            if i % 100 == 0:
                print(f"进度: {i}/{total_chunks}")

        service.close()
        print("\n检测完成")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1:
        asyncio.run(test_from_file(sys.argv[1]))
    else:
        asyncio.run(test_from_microphone())
