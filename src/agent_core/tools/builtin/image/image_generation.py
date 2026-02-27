"""图像生成工具 - 生图能力"""

from src._infrastructure.config import get_settings
from src._infrastructure.llm.application.client import model_client
from src._infrastructure.llm.domain.requests import ImageGenRequest
from src._shared.utils.logger import get_logger

from ...context import ToolResult
from ...core.tool import Tool

logger = get_logger(__name__)


class ImageGenerationTool(Tool):
    """图像生成工具

    根据文本描述生成图像，支持：
    - 多种尺寸
    - 多种艺术风格
    - 负面提示词控制
    """

    name = "generate_image"
    description = """根据文本描述生成图像。

使用场景：
- 根据描述创作图像
- 生成插图、概念图
- 创作艺术作品

支持的参数：
- prompt: 图像描述（必需）
- negative_prompt: 不希望出现的内容
- size: 图像尺寸
- style: 艺术风格
- n: 生成数量（1-4）

提示词技巧：
- 描述要具体、详细
- 可以指定风格（如：油画风格、水彩风格、3D渲染）
- 可以指定光线、角度、构图等"""

    parameters = {
        "type": "object",
        "properties": {
            "prompt": {
                "type": "string",
                "description": "图像描述提示词。详细描述你想要生成的图像内容，如 '一只橘色的猫咪在阳光下的窗台上睡觉，温暖的光线，写实风格'"
            },
            "negative_prompt": {
                "type": "string",
                "description": "负面提示词。描述不希望出现在图像中的内容，如 '模糊、低质量、变形'"
            },
            "size": {
                "type": "string",
                "description": "图像尺寸",
                "enum": ["1024x1024", "720x1280", "1280x720", "768x1024", "1024x768"],
                "default": "1024x1024"
            },
            "style": {
                "type": "string",
                "description": "艺术风格。如：<photography>（摄影）、<anime>（动漫）、<3d cartoon>（3D卡通）等"
            },
            "n": {
                "type": "integer",
                "description": "生成图像数量，1-4 之间",
                "minimum": 1,
                "maximum": 4,
                "default": 1
            },
            "quality": {
                "type": "string",
                "description": "图像质量：standard（标准）或 hd（高清）",
                "enum": ["standard", "hd"],
                "default": "standard"
            }
        },
        "required": ["prompt"]
    }

    category = "image"

    async def execute(
            self,
            prompt: str = "",
            negative_prompt: str | None = None,
            size: str = "1024x1024",
            style: str | None = None,
            n: int = 1,
            quality: str = "standard",
            **kwargs
    ) -> ToolResult:
        if not prompt.strip():
            return ToolResult(output="错误: 必须提供图像描述 (prompt)")

        # 限制生成数量
        n = max(1, min(4, n))

        # 获取配置
        settings = get_settings()
        imagegen_model = settings.imagegen_model if hasattr(settings, 'imagegen_model') else "wanx-v1"

        logger.info(f"[ImageGenerationTool] 开始生成 | model={imagegen_model}, prompt={prompt[:50]}..., size={size}, n={n}")

        try:
            # 创建图像生成请求
            request = ImageGenRequest(
                model=imagegen_model,
                prompt=prompt,
                negative_prompt=negative_prompt,
                size=size,
                n=n,
                style=style,
                quality=quality,
            )

            # 调用图像生成模型
            response = await model_client.invoke(request)

            images = response.images or []

            if not images:
                return ToolResult(output="图像生成失败: 未能生成任何图像")

            # 格式化输出（含 markdown 与结构化 images，供前端预览）
            output = self._format_output(images, prompt, response.revised_prompt)

            logger.info(f"[ImageGenerationTool] 生成完成 | images_count={len(images)}")

            return ToolResult(output=output, images=images)

        except Exception as e:
            logger.error(f"[ImageGenerationTool] 生成失败 | error={str(e)}")
            return ToolResult(output=f"图像生成失败: {str(e)}")

    def _format_output(self, images: list[str], prompt: str, revised_prompt: str | None = None) -> str:
        """格式化输出结果

        Args:
            images: 生成的图像 URL 列表
            prompt: 原始提示词
            revised_prompt: 模型修订后的提示词

        Returns:
            格式化后的输出字符串
        """
        lines = []

        lines.append("## 图像生成结果")
        lines.append("")
        lines.append(f"**原始提示词**: {prompt}")

        if revised_prompt:
            lines.append(f"**优化后提示词**: {revised_prompt}")

        lines.append("")
        lines.append(f"**生成数量**: {len(images)}")
        lines.append("")

        for i, url in enumerate(images, 1):
            lines.append(f"### 图像 {i}")
            lines.append(f"![生成的图像 {i}]({url})")
            lines.append(f"URL: {url}")
            lines.append("")

        return "\n".join(lines)
