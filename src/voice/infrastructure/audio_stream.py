import asyncio
from typing import AsyncGenerator, AsyncIterator
import numpy as np


class AudioStreamProcessor:
    """音频流处理器

    负责：
    1. 音频格式转换（采样率、声道）
    2. 缓存音频帧
    3. 提供音频流迭代器
    """

    DEFAULT_SAMPLE_RATE = 16000
    DEFAULT_CHANNELS = 1
    DEFAULT_FRAME_SIZE = 1280  # 80ms at 16kHz

    def __init__(
        self,
        sample_rate: int = DEFAULT_SAMPLE_RATE,
        frame_size: int = DEFAULT_FRAME_SIZE,
    ):
        self._sample_rate = sample_rate
        self._frame_size = frame_size
        self._buffer = bytearray()

    def feed(self, audio_data: bytes) -> None:
        self._buffer.extend(audio_data)

    def get_frames(self) -> list[np.ndarray]:
        frames = []
        while len(self._buffer) >= self._frame_size:
            frame_data = bytes(self._buffer[: self._frame_size])
            self._buffer = self._buffer[self._frame_size :]
            audio_array = np.frombuffer(frame_data, dtype=np.int16)
            frames.append(audio_array)
        return frames

    def get_frame(self) -> np.ndarray | None:
        frames = self.get_frames()
        return frames[0] if frames else None

    def clear(self) -> None:
        self._buffer.clear()

    @property
    def buffer_size(self) -> int:
        return len(self._buffer)


class AudioStreamReader:
    """异步音频流读取器

    从 WebSocket 读取音频数据并转换为 numpy 数组
    """

    def __init__(self, frame_size: int = 1280):
        self._frame_size = frame_size
        self._processor = AudioStreamProcessor(frame_size=frame_size)

    async def read_websocket(self, websocket) -> AsyncGenerator[np.ndarray, None]:
        """从 WebSocket 读取音频流"""
        try:
            while True:
                audio_data = await websocket.receive_bytes()
                if not audio_data:
                    break
                self._processor.feed(audio_data)

                while True:
                    frame = self._processor.get_frame()
                    if frame is None:
                        break
                    yield frame
        except Exception as e:
            yield np.array([], dtype=np.int16)

    async def read_bytes_stream(
        self, byte_iterator: AsyncIterator[bytes]
    ) -> AsyncGenerator[np.ndarray, None]:
        """从字节迭代器读取音频流"""
        async for audio_data in byte_iterator:
            self._processor.feed(audio_data)

            while True:
                frame = self._processor.get_frame()
                if frame is None:
                    break
                yield frame


def create_audio_stream_from_mic(sample_rate: int = 16000) -> AsyncGenerator[np.ndarray, None]:
    """从麦克风创建音频流（示例）"""
    try:
        import pyaudio

        p = pyaudio.PyAudio()
        stream = p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=sample_rate,
            input=True,
            frames_per_buffer=1280,
        )

        while True:
            data = stream.read(1280, exception_on_overflow=False)
            yield np.frombuffer(data, dtype=np.int16)

    except ImportError:
        yield np.array([], dtype=np.int16)
