from datetime import datetime
from typing import AsyncGenerator
import numpy as np

from src.speech.domain.wakeword import WakeWordResult
from src.speech.infrastructure.openwakeword_adapter import (
    OpenWakeWordAdapter,
    OpenWakeWordConfig,
)
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class WakeWordService:
    DEFAULT_KEYWORD = "hey_jarvis"
    DEFAULT_THRESHOLD = 0.5

    def __init__(
        self,
        adapter: OpenWakeWordAdapter = None,
        keyword: str = DEFAULT_KEYWORD,
        threshold: float = DEFAULT_THRESHOLD,
    ):
        self._adapter = adapter or OpenWakeWordAdapter(
            OpenWakeWordConfig(wakeword_models=[keyword])
        )
        self._keyword = keyword
        self._threshold = threshold
        self._last_detection_time = None
        self._cooldown_seconds = 2.0
        logger.info(f"WakeWordService 初始化完成，唤醒词: {keyword}, 阈值: {threshold}")

    def detect(self, audio_frame: np.ndarray) -> WakeWordResult | None:
        current_time = datetime.now()

        if self._last_detection_time:
            elapsed = (current_time - self._last_detection_time).total_seconds()
            if elapsed < self._cooldown_seconds:
                return None

        predictions = self._adapter.predict(audio_frame)
        confidence = predictions.get(self._keyword, 0.0)

        if confidence > self._threshold:
            self._last_detection_time = current_time
            logger.info(f"检测到唤醒词 {self._keyword}，置信度: {confidence:.3f}")
            return WakeWordResult(
                keyword=self._keyword,
                confidence=confidence,
                timestamp=current_time,
            )

        return None

    def detect_from_clip(self, audio_path: str) -> WakeWordResult | None:
        predictions = self._adapter.predict_clip(audio_path)
        confidence = predictions.get(self._keyword, 0.0)

        if confidence > self._threshold:
            logger.info(f"检测到唤醒词 {self._keyword}，置信度: {confidence:.3f}")
            return WakeWordResult(
                keyword=self._keyword,
                confidence=confidence,
                timestamp=datetime.now(),
            )

        return None

    async def stream_listen(
        self,
        audio_generator: AsyncGenerator[np.ndarray, None],
    ) -> AsyncGenerator[WakeWordResult, None]:
        async for audio_frame in audio_generator:
            result = self.detect(audio_frame)
            if result:
                yield result

    def update_threshold(self, threshold: float):
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"阈值必须在 0.0~1.0 之间: {threshold}")
        self._threshold = threshold
        logger.info(f"唤醒词阈值更新为: {threshold}")

    def reset_cooldown(self):
        self._last_detection_time = None

    def close(self):
        self._adapter.close()
        logger.info("WakeWordService 已关闭")


wake_word_service: WakeWordService | None = None


def get_wake_word_service() -> WakeWordService:
    global wake_word_service
    if wake_word_service is None:
        wake_word_service = WakeWordService()
    return wake_word_service
