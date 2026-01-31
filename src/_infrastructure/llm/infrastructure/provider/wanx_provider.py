"""Wanx ImageGen Provider - 通义万相图像生成"""
import asyncio
import json
import httpx

from src._infrastructure.llm.domain.base import BaseImageGen, ImageGenResponse
from src._infrastructure.llm.domain.requests import ImageGenRequest
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class WanxImageGen(BaseImageGen):
    """阿里云通义万相图像生成模型

    通过 DashScope API 调用图像生成模型，支持：
    - 文生图
    - 多种尺寸
    - 多种风格
    """

    # 支持的尺寸映射
    SIZE_MAP = {
        "1024x1024": "1024*1024",
        "720x1280": "720*1280",
        "1280x720": "1280*720",
        "768x1024": "768*1024",
        "1024x768": "1024*768",
    }

    def __init__(
            self,
            api_key: str,
            model: str = "wanx-v1",
            base_url: str | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.api_url = base_url or "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis"
        self.task_url = "https://dashscope.aliyuncs.com/api/v1/tasks"
        self.client = httpx.AsyncClient(timeout=300.0)

    async def _generate(self, request: ImageGenRequest) -> ImageGenResponse:
        """生成图像

        通义万相使用异步任务模式：
        1. 提交生成任务
        2. 轮询任务状态
        3. 获取生成结果

        Args:
            request: 图像生成请求

        Returns:
            ImageGenResponse: 生成的图像结果
        """
        # 转换尺寸格式
        size = self.SIZE_MAP.get(request.size, "1024*1024")

        payload = {
            "model": self.model,
            "input": {
                "prompt": request.prompt,
            },
            "parameters": {
                "size": size,
                "n": request.n,
            }
        }

        # 添加负面提示词
        if request.negative_prompt:
            payload["input"]["negative_prompt"] = request.negative_prompt

        # 添加风格
        if request.style:
            payload["parameters"]["style"] = request.style

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-DashScope-Async": "enable",  # 启用异步模式
        }

        try:
            logger.info(f"[WanxImageGen] 提交任务 | model={self.model}, prompt={request.prompt[:100]}...")
            response = await self.client.post(self.api_url, json=payload, headers=headers)
            response.raise_for_status()
            result = response.json()
            logger.info(f"[WanxImageGen] 任务响应 | result={json.dumps(result, ensure_ascii=False)}")

            # 获取任务 ID
            task_id = result.get("output", {}).get("task_id")
            if not task_id:
                raise RuntimeError(f"WanxImageGen API error: No task_id in response: {result}")

            # 轮询任务状态
            images = await self._poll_task(task_id)

            return ImageGenResponse(
                images=images,
                metadata={"task_id": task_id}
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

    async def _poll_task(self, task_id: str, max_retries: int = 60, interval: float = 2.0) -> list[str]:
        """轮询任务状态

        Args:
            task_id: 任务 ID
            max_retries: 最大重试次数
            interval: 轮询间隔（秒）

        Returns:
            list[str]: 生成的图像 URL 列表
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
        }

        for i in range(max_retries):
            try:
                response = await self.client.get(
                    f"{self.task_url}/{task_id}",
                    headers=headers
                )
                response.raise_for_status()
                result = response.json()

                task_status = result.get("output", {}).get("task_status")
                logger.info(f"[WanxImageGen] 任务状态 | task_id={task_id}, status={task_status}, retry={i+1}")

                if task_status == "SUCCEEDED":
                    # 提取图像 URL
                    results = result.get("output", {}).get("results", [])
                    images = [r.get("url") for r in results if r.get("url")]
                    return images

                elif task_status == "FAILED":
                    error_msg = result.get("output", {}).get("message", "Unknown error")
                    raise RuntimeError(f"WanxImageGen task failed: {error_msg}")

                elif task_status in ["PENDING", "RUNNING"]:
                    await asyncio.sleep(interval)
                else:
                    raise RuntimeError(f"WanxImageGen unknown task status: {task_status}")

            except httpx.HTTPStatusError as e:
                logger.error(f"[WanxImageGen] 轮询错误 | {str(e)}")
                await asyncio.sleep(interval)

        raise RuntimeError(f"WanxImageGen task timeout after {max_retries * interval} seconds")

    async def close(self):
        """关闭 HTTP 客户端"""
        await self.client.aclose()
