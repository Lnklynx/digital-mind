"""Qwen/DashScope ASR Provider"""
import tempfile
from uuid import uuid4

import dashscope
from dashscope.audio.asr import Transcription

from src._infrastructure.llm.domain.base import BaseASR, ModelResponse
from src._infrastructure.llm.domain.requests import ASRRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class QwenASR(BaseASR):
    """阿里云 Qwen 语音识别（支持 paraformer 和 qwen3-asr 系列）"""

    def __init__(self, api_key: str, model: str = "qwen3-asr-flash", storage=None):
        self.api_key = api_key
        self.model = model
        self.storage = storage

    async def _transcribe(self, request: ASRRequest) -> ModelResponse:
        """转录音频数据"""
        # 获取音频 URL
        file_url = await self._get_audio_url(request)

        # 根据模型类型选择不同的 API
        if self.model.startswith("qwen3-asr"):
            return await self._transcribe_qwen3(file_url, request.language)
        else:
            return await self._transcribe_paraformer(file_url)

    async def _get_audio_url(self, request: ASRRequest) -> str:
        """获取音频 URL（优先使用提供的 URL，否则上传到 OSS）"""
        # 优先使用 audio_url（如果提供了）
        if request.audio_url:
            logger.info(f"Using provided audio URL: {request.audio_url}")
            return request.audio_url

        # 如果配置了 OSS 存储，上传到 OSS 获取公网 URL
        if self.storage is not None and hasattr(self.storage, 'get_public_url'):
            key = f"audio/{uuid4().hex}.wav"
            self.storage.put_object(key, request.audio_data, content_type="audio/wav")
            file_url = self.storage.get_public_url(key)
            logger.info(f"Uploaded audio to OSS: {file_url}")
            return file_url

        # 降级方案：使用本地文件
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(request.audio_data)
            temp_path = f.name
        logger.warning("Using local file path, may not work properly")
        return f"file://{temp_path}"

    async def _transcribe_qwen3(self, audio_url: str, language: str | None) -> ModelResponse:
        """使用 qwen3-asr 系列模型进行识别"""
        logger.info(f"Using Qwen3 ASR model: {self.model}")

        # 构建消息格式
        messages = [
            {
                "role": "system",
                "content": [
                    {"text": ""},  # Context 配置
                ]
            },
            {
                "role": "user",
                "content": [
                    {"audio": audio_url},
                ]
            }
        ]

        # 配置 ASR 选项
        asr_options = {
            "enable_lid": True,  # 启用语言识别
            "enable_itn": False,  # 禁用逆文本正则化
        }

        # 如果指定了语言，添加到选项中
        if language:
            asr_options["language"] = language

        # 调用 MultiModalConversation API
        response = dashscope.MultiModalConversation.call(
            api_key=self.api_key,
            model=self.model,
            messages=messages,
            result_format="message",
            asr_options=asr_options,
        )

        # 检查响应状态
        if response.status_code != 200:
            error_msg = f"ASR error: {response.message if hasattr(response, 'message') else 'Unknown error'}"
            logger.error(error_msg)
            raise RuntimeError(error_msg)

        # 提取识别结果
        if hasattr(response, 'output') and response.output:
            choices = response.output.get('choices', [])
            if choices:
                message = choices[0].get('message', {})
                content = message.get('content', [])
                if content:
                    # 提取文本内容
                    for item in content:
                        if isinstance(item, dict) and 'text' in item:
                            return ModelResponse(content=item['text'])

        logger.warning("No transcription result found")
        return ModelResponse(content="")

    async def _transcribe_paraformer(self, file_url: str) -> ModelResponse:
        """使用 paraformer 系列模型进行识别（旧 API）"""
        logger.info(f"Using Paraformer model: {self.model}")

        # 使用异步调用方式
        task_response = Transcription.async_call(
            model=self.model,
            file_urls=[file_url],
            api_key=self.api_key,
        )

        # 等待任务完成
        response = Transcription.wait(task=task_response.output.task_id, api_key=self.api_key)

        if response.status_code != 200:
            raise RuntimeError(f"ASR error: {response.message}")

        # 检查任务状态
        if hasattr(response.output, 'task_status') and response.output.task_status == 'FAILED':
            raise RuntimeError(f"ASR task failed: task_id={response.output.task_id}")

        result = response.output
        transcripts = result.get("results", [])
        if not transcripts:
            return ModelResponse(content="")

        transcript = transcripts[0]
        transcription_url = transcript.get("transcription_url", "")

        if transcription_url.startswith("http"):
            import httpx
            resp = httpx.get(transcription_url)
            data = resp.json()
            text = data.get("transcripts", [{}])[0].get("text", "")
        else:
            text = transcription_url

        return ModelResponse(content=text)
