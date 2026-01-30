from src._infrastructure.llm import ASRRequest
from src._infrastructure.llm.application.client import model_client
from src.speech.domain.entities import TranscriptionResult


class SpeechService:
    def __init__(self, model: str = "qwen3-asr-flash"):
        self.model = model

    async def transcribe_from_url(self, audio_url: str, language: str | None = None) -> TranscriptionResult:
        """转录音频数据（通过 URL）"""
        request = ASRRequest(model=self.model, audio_url=audio_url, language=language)
        response = await model_client.invoke(request)
        return TranscriptionResult(
            text=response.content or "",
            duration=0.0,
            language=language or "zh",
        )


# 全局唯一实例
speech_service = SpeechService(model="qwen3-asr-flash")
