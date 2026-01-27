"""Qwen/DashScope ASR Provider"""
import dashscope
from dashscope.audio.asr import Transcription

from src._infrastructure.llm.domain.base import BaseASR, ModelResponse
from src._infrastructure.llm.domain.requests import ASRRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class QwenASR(BaseASR):
    """阿里云 Qwen 语音识别（支持 paraformer 和 qwen3-asr 系列）"""

    def __init__(self, api_key: str, model: str = "qwen3-asr-flash"):
        self.api_key = api_key
        self.model = model

    async def _transcribe(self, request: ASRRequest) -> ModelResponse:
        """转录音频数据"""
        # 根据模型类型选择不同的 API
        if self.model.startswith("qwen3-asr"):
            return await self._transcribe_qwen3(request.audio_url, request.language)
        else:
            return await self._transcribe_paraformer(request.audio_url)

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
