"""Wanx ImageGen Provider - 通义万相图像生成"""
import json
import httpx

from src._infrastructure.llm.domain.base import BaseImageGen, ImageGenResponse
from src._infrastructure.llm.domain.requests import ImageGenRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class WanxImageGen(BaseImageGen):
    """阿里云通义万相图像生成模型

    通过 DashScope multimodal-generation API 调用，支持 wan2.6-t2i 等模型：
    - 文生图（同步调用，单次请求返回结果）
    - 多种尺寸
    - 官方文档: https://help.aliyun.com/zh/model-studio/wan-image-generation-api-reference
    """

    # 支持的尺寸映射（wan2.6 支持 768*768 ~ 1280*1280，宽高比 1:4 ~ 4:1）
    SIZE_MAP = {
        "1024x1024": "1024*1024",
        "1280x1280": "1280*1280",
        "720x1280": "720*1280",
        "1280x720": "1280*720",
        "768x1024": "768*1024",
        "1024x768": "1024*768",
    }

    def __init__(
            self,
            api_key: str,
            model: str = "wan2.6-t2i",
            base_url: str | None = None,
    ):
        self.api_key = api_key
        self.model = model
        # wan2.6-t2i 使用 multimodal-generation API，非旧的 text2image/image-synthesis
        self.api_url = base_url or "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
        self.client = httpx.AsyncClient(timeout=120.0)

    async def _generate(self, request: ImageGenRequest) -> ImageGenResponse:
        """生成图像

        使用 multimodal-generation API 同步调用，单次请求直接返回结果。

        Args:
            request: 图像生成请求

        Returns:
            ImageGenResponse: 生成的图像结果
        """
        # 转换尺寸格式
        size = self.SIZE_MAP.get(request.size, "1280*1280")

        payload = {
            "model": self.model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"text": request.prompt}
                        ]
                    }
                ]
            },
            "parameters": {
                "prompt_extend": True,
                "watermark": False,
                "n": request.n,
                "negative_prompt": request.negative_prompt or "",
                "size": size,
            }
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            logger.info(f"[WanxImageGen] 请求 | model={self.model}, prompt={request.prompt[:100]}...")
            response = await self.client.post(self.api_url, json=payload, headers=headers)
            response.raise_for_status()
            result = response.json()
            logger.info(f"[WanxImageGen] 响应 | result={json.dumps(result, ensure_ascii=False)[:500]}...")

            # 解析 multimodal-generation 响应: output.choices[0].message.content
            images = self._parse_response(result)
            if not images:
                raise RuntimeError(f"WanxImageGen API error: No images in response: {result}")

            return ImageGenResponse(
                images=images,
                metadata={"request_id": result.get("request_id")}
            )

        except httpx.HTTPStatusError as e:
            try:
                error_data = e.response.json()
                error_msg = error_data.get("message", str(e))
            except Exception:
                error_msg = str(e)
            logger.error(f"[WanxImageGen] HTTP 错误 | {error_msg}")
            raise RuntimeError(f"WanxImageGen API error: {error_msg}")
        except Exception as e:
            logger.error(f"[WanxImageGen] 错误 | {str(e)}")
            raise RuntimeError(f"WanxImageGen API error: {str(e)}")

    def _parse_response(self, result: dict) -> list[str]:
        """从 multimodal-generation 响应中提取图像 URL"""
        choices = result.get("output", {}).get("choices", [])
        images = []
        for choice in choices:
            content = choice.get("message", {}).get("content", [])
            for item in content:
                if item.get("type") == "image" and item.get("image"):
                    images.append(item["image"])
        return images

    async def close(self):
        """关闭 HTTP 客户端"""
        await self.client.aclose()
