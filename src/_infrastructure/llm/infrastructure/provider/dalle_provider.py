"""DALL-E ImageGen Provider - OpenAI 图像生成"""
from openai import AsyncOpenAI

from src._infrastructure.llm.domain.base import BaseImageGen, ImageGenResponse
from src._infrastructure.llm.domain.requests import ImageGenRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class DallEImageGen(BaseImageGen):
    """OpenAI DALL-E 图像生成模型

    通过 OpenAI API 调用图像生成模型，支持：
    - 文生图
    - 高质量图像生成
    - 自动提示词优化
    """

    def __init__(
            self,
            api_key: str,
            model: str = "dall-e-3",
            base_url: str | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.client = AsyncOpenAI(api_key=api_key, base_url=base_url)

    async def _generate(self, request: ImageGenRequest) -> ImageGenResponse:
        """生成图像

        Args:
            request: 图像生成请求

        Returns:
            ImageGenResponse: 生成的图像结果
        """
        try:
            logger.info(f"[DallEImageGen] 请求 | model={self.model}, prompt={request.prompt[:100]}...")

            kwargs = {
                "model": self.model,
                "prompt": request.prompt,
                "size": request.size,
                "n": request.n,
                "quality": request.quality,
            }

            # DALL-E 3 支持风格参数
            if request.style and self.model == "dall-e-3":
                kwargs["style"] = request.style

            response = await self.client.images.generate(**kwargs)

            logger.info(f"[DallEImageGen] 响应 | model={self.model}, images_count={len(response.data)}")

            # 提取图像 URL
            images = [img.url for img in response.data if img.url]

            # 提取修订后的提示词（DALL-E 3 特性）
            revised_prompt = None
            if response.data and hasattr(response.data[0], 'revised_prompt'):
                revised_prompt = response.data[0].revised_prompt

            return ImageGenResponse(
                images=images,
                revised_prompt=revised_prompt,
            )

        except Exception as e:
            logger.error(f"[DallEImageGen] 错误 | {str(e)}")
            raise RuntimeError(f"DallEImageGen API error: {str(e)}")
