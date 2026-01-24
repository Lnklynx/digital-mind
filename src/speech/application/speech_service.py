from src.llm.domain.requests import ASRRequest
from src.llm import get_model_client
from src.speech.domain.entities import TranscriptionResult


class SpeechService:
    def __init__(self, model: str = "qwen3-asr-flash"):
        self.model = model

    async def transcribe(self, audio_data: bytes, language: str | None = None) -> TranscriptionResult:
        """转录音频数据（直接上传音频文件）"""
        request = ASRRequest(model=self.model, audio_data=audio_data, language=language)
        model_client = get_model_client()
        response = await model_client.invoke(request)
        return TranscriptionResult(
            text=response.text or "",
            duration=0.0,
            language=language or "zh",
        )

    async def transcribe_from_url(self, audio_url: str, language: str | None = None) -> TranscriptionResult:
        """转录音频数据（通过 URL）"""
        request = ASRRequest(model=self.model, audio_url=audio_url, language=language)
        model_client = get_model_client()
        response = await model_client.invoke(request)
        return TranscriptionResult(
            text=response.text or "",
            duration=0.0,
            language=language or "zh",
        )
