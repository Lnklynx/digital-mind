"""ReadResourceTool - 读取资源内容工具

用于按需读取上传的资源内容，支持分页读取大文档。
"""

from src._shared.utils.logger import get_logger
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)


class ReadResourceTool(Tool):
    """读取资源内容工具"""

    name = "read_resource"
    description = """Read content from uploaded resources (documents, files, etc.)

Use cases:
- Read large documents that were not inlined
- Access file content on demand

Parameters:
- resource_id: Resource ID (required)
- offset: Character offset to start reading (optional, default 0)
- limit: Number of characters to read (optional, default 5000)

Usage examples:
- Read from beginning: read_resource(resource_id="file_123")
- Read with pagination: read_resource(resource_id="file_123", offset=5000, limit=5000)
"""

    parameters = {
        "type": "object",
        "properties": {
            "resource_id": {
                "type": "string",
                "description": "Resource ID to read"
            },
            "offset": {
                "type": "integer",
                "description": "Character offset to start reading",
                "default": 0,
                "minimum": 0
            },
            "limit": {
                "type": "integer",
                "description": "Number of characters to read",
                "default": 5000,
                "minimum": 100,
                "maximum": 10000
            }
        },
        "required": ["resource_id"]
    }

    async def execute(self, resource_id: str, offset: int = 0, limit: int = 5000, **kwargs):
        """读取资源内容，支持分页"""
        try:
            # 1. 获取资源
            from src.resource.application.resource_service import resource_service
            resource = await resource_service.get_resource(resource_id)

            if not resource:
                return ToolResult(
                    output=f"错误: 资源不存在 (resource_id: {resource_id})",
                )

            # 2. 提取内容
            content = self._extract_content(resource)

            # 3. 分页返回
            total = len(content)
            end = min(offset + limit, total)
            chunk = content[offset:end]

            # 4. 构建输出
            output = f"[{resource.filename}] Content ({offset:,} - {end:,} / {total:,} characters)\n"
            output += "─" * 60 + "\n"
            output += chunk + "\n"
            output += "─" * 60

            if end < total:
                remaining = total - end
                output += f"\n未完，剩余 {remaining:,} 字符"
                output += f"\n继续读取: read_resource(resource_id='{resource_id}', offset={end})"
            else:
                output += "\n已读取完毕"

            logger.info(
                f"资源读取成功 | resource_id: {resource_id}, "
                f"filename: {resource.filename}, "
                f"offset: {offset}, limit: {limit}, "
                f"returned: {len(chunk)}"
            )

            return ToolResult(output=output)

        except Exception as e:
            logger.error(f"资源读取失败 | resource_id: {resource_id}, error: {e}", exc_info=True)
            return ToolResult(
                output=f"错误: 资源读取失败 - {str(e)}",
            )

    def _extract_content(self, resource) -> str:
        """提取资源内容"""
        # 1. 优先使用已提取的文本
        if hasattr(resource, "extracted_text") and resource.extracted_text:
            return resource.extracted_text

        # 2. 使用文档加载器提取
        from src.knowledge.infrastructure.external.document_loader import DocumentLoader
        from src.resource.application.resource_service import resource_service

        data = resource_service.get_content_bytes(resource)
        content = DocumentLoader.load_from_file_object(data, resource.filename)

        return content
