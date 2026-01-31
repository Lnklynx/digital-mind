"""OpenAI Vision Provider - GPT-4o 视觉模型"""
import json
from openai import AsyncOpenAI

from src._shared.domain import TokenUsage
from src._infrastructure.llm.domain.base import BaseVision, VisionResponse
from src._infrastructure.llm.domain.requests import VisionRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class OpenAIVision(BaseVision):
    """OpenAI GPT-4o 视觉模型

    通过 OpenAI API 调用多模态视觉模型，支持：
    - 图像理解和描述
    - OCR 文字识别
    - 图像问答
    - 复杂推理
    """

    def __init__(
            self,
            api_key: str,
            model: str = "gpt-4o",
            base_url: str | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    async def _analyze(self, request: VisionRequest) -> VisionResponse:
        """分析图像

        Args:
            request: 视觉请求

        Returns:
            VisionResponse: 图像分析结果
        """
        # 构建多模态内容
        content = []

        # 添加图像
        if request.image_url:
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": request.image_url,
                    "detail": request.detail
                }
            })
        elif request.image_base64:
            content.append({
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{request.image_base64}",
                    "detail": request.detail
                }
            })
        else:
            raise ValueError("必须提供 image_url 或 image_base64")

        # 添加文本提示
        content.append({
            "type": "text",
            "text": request.prompt
        })

        try:
            logger.info(f"[OpenAIVision] 请求 | model={self.model}, prompt={request.prompt[:100]}...")

            kwargs = {
                "model": self.model,
                "messages": [
                    {
                        "role": "user",
                        "content": content
                    }
                ],
                "temperature": request.temperature,
            }

            if request.max_tokens:
                kwargs["max_tokens"] = request.max_tokens

            response = await self.client.chat.completions.create(**kwargs)

            logger.info(f"[OpenAIVision] 响应 | model={self.model}, usage={response.usage}")

            # 解析响应
            content_text = response.choices[0].message.content or ""

            # 解析 usage
            usage = None
            if response.usage:
                usage = TokenUsage(
                    prompt_tokens=response.usage.prompt_tokens,
                    completion_tokens=response.usage.completion_tokens,
                    total_tokens=response.usage.total_tokens,
                )

            return VisionResponse(
                content=content_text,
                usage=usage,
            )

        except Exception as e:
            logger.error(f"[OpenAIVision] 错误 | {str(e)}")
            raise RuntimeError(f"OpenAIVision API error: {str(e)}")
