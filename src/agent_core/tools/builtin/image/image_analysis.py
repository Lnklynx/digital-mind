"""图像分析工具 - 识图能力"""

import base64

from src._infrastructure.config import get_settings
from src._infrastructure.llm.application.client import model_client
from src._infrastructure.llm.domain.requests import VisionRequest
from src._shared.utils.logger import get_logger

from ...context import ToolResult
from ...core.tool import Tool

logger = get_logger(__name__)


class ImageAnalysisTool(Tool):
    """图像分析工具

    分析和理解图像内容，支持：
    - 通用图像理解：描述图片内容、回答图片相关问题
    - OCR 文字识别：提取图片中的文字
    - 文档分析：分析表格、公式等结构化内容
    """

    name = "analyze_image"
    description = """分析和理解图像内容。

使用场景：
- 描述图片内容和场景
- 回答关于图片的问题
- 提取图片中的文字（OCR）
- 分析文档、表格、公式等

支持的图像来源：
- image_url: 图像的 URL 地址
- resource_id: 已上传到系统的资源 ID

分析模式：
- general: 通用图像理解（默认）
- ocr: 专注于文字提取
- document: 文档分析（表格、公式等）"""

    parameters = {
        "type": "object",
        "properties": {
            "image_url": {
                "type": "string",
                "description": "图像 URL 地址。支持 http/https 协议的图片链接"
            },
            "resource_id": {
                "type": "string",
                "description": "已上传资源的 ID。如果用户上传了图片，使用此参数"
            },
            "prompt": {
                "type": "string",
                "description": "分析提示词。描述你想了解图片的什么内容，如 '描述这张图片' 或 '图片中有什么文字'"
            },
            "mode": {
                "type": "string",
                "description": "分析模式：general（通用理解）、ocr（文字提取）、document（文档分析）",
                "enum": ["general", "ocr", "document"],
                "default": "general"
            },
            "detail": {
                "type": "string",
                "description": "细节级别：auto（自动）、low（低，更快）、high（高，更精确）",
                "enum": ["auto", "low", "high"],
                "default": "auto"
            }
        },
        "required": ["prompt"]
    }

    category = "image"

    # 模式对应的提示词前缀
    MODE_PROMPTS = {
        "general": "",
        "ocr": "请仔细识别并提取图片中的所有文字内容。",
        "document": "请分析这个文档图片，识别其中的文字、表格、公式等结构化内容。"
    }

    async def execute(
            self,
            prompt: str = "",
            image_url: str | None = None,
            resource_id: str | None = None,
            mode: str = "general",
            detail: str = "auto",
            **kwargs
    ) -> ToolResult:
        if not prompt.strip():
            return ToolResult(output="错误: 必须提供分析提示词 (prompt)")

        if not image_url and not resource_id:
            return ToolResult(output="错误: 必须提供 image_url 或 resource_id")

        # 处理资源 ID（从存储服务获取 base64 数据）
        actual_image_url = image_url
        image_base64 = None

        if resource_id:
            # 使用 base64 方式处理本地资源
            image_base64 = await self._get_resource_base64(resource_id)
            if not image_base64:
                return ToolResult(output=f"错误: 无法获取资源 {resource_id} 的数据")
            actual_image_url = None  # 使用 base64 时不需要 URL

        # 构建完整提示词
        mode_prefix = self.MODE_PROMPTS.get(mode, "")
        full_prompt = f"{mode_prefix}{prompt}" if mode_prefix else prompt

        # 获取配置
        settings = get_settings()
        vision_model = settings.vision_model if hasattr(settings, 'vision_model') else "qwen3-vl-plus"

        logger.info(f"[ImageAnalysisTool] 开始分析 | model={vision_model}, mode={mode}, prompt={prompt[:50]}...")

        try:
            # 创建视觉请求
            request = VisionRequest(
                model=vision_model,
                prompt=full_prompt,
                image_url=actual_image_url,
                image_base64=image_base64,
                detail=detail,
            )

            # 调用视觉模型
            response = await model_client.invoke(request)

            result_text = response.content or "无法获取分析结果"

            # 格式化输出
            output = self._format_output(result_text, mode, response.usage)

            logger.info(f"[ImageAnalysisTool] 分析完成 | result_length={len(result_text)}")

            return ToolResult(output=output)

        except Exception as e:
            logger.error(f"[ImageAnalysisTool] 分析失败 | error={str(e)}")
            return ToolResult(output=f"图像分析失败: {str(e)}")

    async def _get_resource_base64(self, resource_id: str) -> str | None:
        """从存储服务获取资源的 base64 编码数据

        Args:
            resource_id: 资源 ID（资源表中的 file_id，非 OSS key）

        Returns:
            资源的 base64 编码字符串，如果获取失败返回 None
        """
        try:
            from src.resource.application.resource_service import resource_service

            # 先通过 resource_id 查询资源记录，获取 storage_key
            resource = await resource_service.get_resource(resource_id)
            if not resource:
                logger.error(f"[ImageAnalysisTool] 资源不存在 | resource_id={resource_id}")
                return None

            # 通过资源服务获取 base64 编码（内部使用 storage_key 访问存储）
            base64_data = resource_service.get_content_base64(resource)
            return base64_data
        except Exception as e:
            logger.error(f"[ImageAnalysisTool] 获取资源 base64 失败 | resource_id={resource_id}, error={str(e)}")
            return None

    def _format_output(self, content: str, mode: str, usage=None) -> str:
        """格式化输出结果

        Args:
            content: 分析结果内容
            mode: 分析模式
            usage: Token 使用统计

        Returns:
            格式化后的输出字符串
        """
        lines = []

        # 模式标题
        mode_titles = {
            "general": "图像分析结果",
            "ocr": "文字识别结果",
            "document": "文档分析结果"
        }
        lines.append(f"## {mode_titles.get(mode, '分析结果')}")
        lines.append("")
        lines.append(content)

        # 添加使用统计（如果有）
        if usage:
            lines.append("")
            lines.append(f"---")
            lines.append(f"*Token 使用: {usage.total_tokens}*")

        return "\n".join(lines)
