"""Speech 模块 - 输入通道

职责：语音识别（ASR）

定位：输入通道，将语音转换为文本，作为用户输入的一种方式。
底层委托给 llm 模块的 ASR 能力。

架构：
- domain/: 领域层（TranscriptionResult）
- application/: 应用层（SpeechService）
- api/: API 层（语音识别接口）

未来演进：
- 可集成到 Chat 流程，支持语音输入对话
- 可扩展为语音对话模块（ASR + TTS）
"""

from src.speech.application.speech_service import SpeechService
from src.speech.application.wakeword_service import (
    WakeWordService,
    get_wake_word_service,
)
from src.speech.domain.entities import TranscriptionResult
from src.speech.domain.wakeword import WakeWordResult

__all__ = [
    "SpeechService",
    "WakeWordService",
    "get_wake_word_service",
    "TranscriptionResult",
    "WakeWordResult",
]
