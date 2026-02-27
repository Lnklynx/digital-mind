"""Qwen Vision Provider - 通义千问视觉模型"""
import json
import httpx

from src._shared.domain import TokenUsage
from src._infrastructure.llm.domain.base import BaseVision, VisionResponse
from src._infrastructure.llm.domain.requests import VisionRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class QwenVision(BaseVision):
    """阿里云通义千问视觉模型（qwen3-vl-plus）

    通过 DashScope API 调用多模态视觉模型，支持：
    - 图像理解和描述
    - OCR 文字识别
    - 图像问答
    - 文档分析
    """

    def __init__(
            self,
            api_key: str,
            model: str = "qwen3-vl-plus",
            base_url: str | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.api_url = base_url or "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
        self.client = httpx.AsyncClient(timeout=120.0)

    async def _analyze(self, request: VisionRequest) -> VisionResponse:
        """分析图像

        Args:
            request: 视觉请求

        Returns:
            VisionResponse: 图像分析结果
        """
        # 构建多模态内容（DashScope 原生格式）
        content = []

        # 添加图像
        if request.image_url:
            content.append({
                "image": request.image_url
            })
        elif request.image_base64:
            # DashScope 支持 data URI 格式
            content.append({
                "image": f"data:image/png;base64,{request.image_base64}"
            })
        else:
            raise ValueError("必须提供 image_url 或 image_base64")

        # 添加文本提示
        content.append({
            "text": request.prompt
        })

        payload = {
            "model": self.model,
            "input": {
                "messages": [
                    {
                        "role": "user",
                        "content": content
                    }
                ]
            },
            "parameters": {
                "temperature": request.temperature,
            }
        }

        if request.max_tokens:
            payload["parameters"]["max_tokens"] = request.max_tokens

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

        try:
            logger.info(f"[QwenVision] 请求 | model={self.model}, prompt={request.prompt[:100]}...")
            response = await self.client.post(self.api_url, json=payload, headers=headers)
            response.raise_for_status()
            result = response.json()
            logger.info(f"[QwenVision] 响应 | result={json.dumps(result, ensure_ascii=False)[:500]}...")

            # 解析响应
            output = result.get("output", {})
            content_text = ""

            if "choices" in output and output["choices"]:
                message = output["choices"][0].get("message", {})
                # 处理多模态响应内容
                msg_content = message.get("content", [])
                if isinstance(msg_content, str):
                    content_text = msg_content
                elif isinstance(msg_content, list):
                    # 提取文本内容
                    # DashScope 响应格式可能是:
                    # - [{"type": "text", "text": "..."}] (标准格式)
                    # - [{"text": "..."}] (简化格式)
                    for item in msg_content:
                        if isinstance(item, dict):
                            # 优先检查 text 字段（兼容两种格式）
                            if "text" in item:
                                content_text += item["text"]
                        elif isinstance(item, str):
                            content_text += item
            elif "text" in output:
                content_text = output["text"]
            else:
                raise RuntimeError(f"QwenVision API error: Invalid response format: {result}")

            # 解析 usage
            usage = None
            if "usage" in result:
                u = result["usage"]
                usage = TokenUsage(
                    prompt_tokens=u.get("input_tokens", 0),
                    completion_tokens=u.get("output_tokens", 0),
                    total_tokens=u.get("total_tokens", 0),
                )

            return VisionResponse(
                content=content_text,
                usage=usage,
            )

        except httpx.HTTPStatusError as e:
            try:
                error_data = e.response.json()
                error_msg = error_data.get("message", str(e))
            except Exception:
                error_msg = str(e)
            logger.error(f"[QwenVision] HTTP 错误 | {error_msg}")
            raise RuntimeError(f"QwenVision API error: {error_msg}")
        except Exception as e:
            logger.error(f"[QwenVision] 错误 | {str(e)}")
            raise RuntimeError(f"QwenVision API error: {str(e)}")

    async def close(self):
        """关闭 HTTP 客户端"""
        await self.client.aclose()
