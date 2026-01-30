"""
ContextRetrieveTool - 外部上下文检索工具
用于检索存储在 Warm Context 中的大型内容（工具输出、附件、网页源码等）
"""
from typing import TYPE_CHECKING
from src.agent_core.tools.core.tool import Tool
from src.agent_core.tools.context import ToolExecutionContext, ToolResult
from src.agent_core.context.types import WarmContent

if TYPE_CHECKING:
    from src.agent_core.context import ContextService


class ContextRetrieveTool(Tool):
    """上下文检索工具

    通过依赖注入获取ContextService引用，避免直接持有会话数据。
    """

    name = "context_retrieve"
    description = """Retrieve large content stored in external context (tool outputs, attachments, web page source, etc.).

Use cases:
- Get full content when summaries are insufficient for the task
- View detailed output from tool executions
- Read uploaded file content
- Retrieve web page source code

Available actions:
- list: List all available external references (discover what content is available)
- peek: Quick preview of content head and tail (understand structure, good for code/logs)
- search: Keyword search to locate content (returns match positions and context)
- get: Extract content by offset (precise reading)

Parameters:
- action: Action type (required)
- ref_id: Reference ID (required for peek/search/get, not needed for list)
- keyword: Search keyword (required for search)
- offset/limit/line_mode: Extraction parameters (optional for get)

Usage examples:
- Discover content: context_retrieve(action="list")
- Preview content: context_retrieve(action="peek", ref_id="ref_xxx")
- Search content: context_retrieve(action="search", ref_id="ref_xxx", keyword="error")
- Read content: context_retrieve(action="get", ref_id="ref_xxx", offset=0, limit=2000)"""

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "Action type. Options: list (list all references), peek (preview head/tail), search (keyword search), get (extract content)",
                "enum": ["list", "peek", "search", "get"]
            },
            "ref_id": {
                "type": "string",
                "description": "Reference ID. Not needed for list action, required for other actions. Format is usually 'ref_xxx', can be obtained via list action"
            },
            "keyword": {
                "type": "string",
                "description": "Search keyword. Only used for search action. Supports case-insensitive text matching"
            },
            "offset": {
                "type": "integer",
                "description": "Character offset. Used for get action, specifies where to start reading. Default 0 (from beginning)",
                "default": 0,
                "minimum": 0
            },
            "limit": {
                "type": "integer",
                "description": "Number of characters to read. Used for get action, specifies how many characters to read. Default 2000, recommended range 500-5000",
                "default": 2000,
                "minimum": 100,
                "maximum": 10000
            },
            "line_mode": {
                "type": "boolean",
                "description": "Whether to add line numbers. Used for get action, when true, adds line numbers before each line. Default true, suitable for reading code and logs",
                "default": True
            }
        },
        "required": ["action"]
    }

    def __init__(self, context_service: "ContextService"):
        """初始化工具

        Args:
            context_service: 上下文服务（依赖注入）
        """
        self._context_service = context_service

    async def execute(self, ctx: ToolExecutionContext | None = None, **kwargs) -> str | ToolResult:
        if not ctx:
            return ToolResult(output="错误: 缺少执行上下文")

        action = kwargs.get("action")
        if not action:
            return ToolResult(output="错误: 缺少必需参数 'action'")

        uid = ctx.conversation_id
        ref_id = kwargs.get("ref_id")

        try:
            if action == "list":
                return await self._do_list(uid)

            if not ref_id:
                return ToolResult(output=f"错误: {action} 操作必须提供 ref_id 参数")

            wc = await self._context_service.resolve_ref(uid, ref_id)
            if wc is None:
                return ToolResult(output=f"错误: 引用 ID [{ref_id}] 不存在或已过期")

            if action == "peek":
                return self._do_peek(wc, ref_id)
            elif action == "search":
                keyword = kwargs.get("keyword", "")
                return self._do_search(wc, keyword, ref_id)
            elif action == "get":
                return self._do_get(
                    wc,
                    ref_id,
                    kwargs.get("offset", 0),
                    kwargs.get("limit", 2000),
                    kwargs.get("line_mode", True)
                )
            else:
                return ToolResult(output=f"错误: 未知操作类型 '{action}'")

        except Exception as e:
            return ToolResult(output=f"执行异常: {str(e)}")

    async def _do_list(self, uid: str) -> ToolResult:
        refs = await self._context_service.list_refs(uid)
        if not refs:
            return ToolResult(output="当前无外部引用内容。")

        res = ["可用外部引用列表:"]
        for ref_id, wc in refs:
            res.append(f"  • {ref_id}")
            res.append(f"    └─ 大小: {wc.char_count:,} 字符 ({wc.line_count} 行)")
            type_info = wc.content_type
            if wc.source_type:
                type_info += f"/{wc.source_type}"
            res.append(f"    └─ 类型: {type_info} | 格式: {wc.detected_format}")
            if wc.source_tool:
                res.append(f"    └─ 来源工具: {wc.source_tool}")
            if wc.metadata:
                meta_str = ", ".join(f"{k}={v}" for k, v in wc.metadata.items())
                res.append(f"    └─ 元数据: {meta_str}")
        return ToolResult(output="\n".join(res))

    def _do_peek(self, wc: WarmContent, ref_id: str) -> ToolResult:
        content = wc.content
        size = wc.char_count
        if size <= 1200:
            return ToolResult(
                output=f"[{ref_id}] 内容较短，完整展示：\n\n{content}",
                skip_compression=True
            )

        head = content[:600]
        tail = content[-600:]
        msg = f"[{ref_id}] 快速预览（{size:,} 字符, {wc.line_count} 行, {wc.detected_format}）\n\n"
        msg += f"{'─' * 50}\n[HEAD - 前 600 字符]\n{'─' * 50}\n{head}\n\n"
        msg += f"... 中间省略 {size - 1200:,} 字符 ...\n\n"
        msg += f"{'─' * 50}\n[TAIL - 后 600 字符]\n{'─' * 50}\n{tail}"
        return ToolResult(output=msg, skip_compression=True)

    def _do_search(self, wc: WarmContent, keyword: str, ref_id: str) -> ToolResult:
        if not keyword:
            return ToolResult(output="错误: search 操作必须提供 keyword 参数")

        import re
        content = wc.content
        matches = [m.start() for m in re.finditer(re.escape(keyword), content, re.IGNORECASE)]

        if not matches:
            return ToolResult(output=f"未在 [{ref_id}] 中找到关键词 '{keyword}'")

        count = len(matches)
        res = [f"在 [{ref_id}] 中找到 {count} 处匹配 (关键词: '{keyword}'):\n"]

        for i, pos in enumerate(matches[:15], 1):
            start = max(0, pos - 40)
            end = min(len(content), pos + len(keyword) + 40)
            snippet = content[start:end].replace("\n", " ")
            line_num = wc.get_line_at_offset(pos)
            res.append(f"{i:2d}. 行 {line_num}, 位置 {pos:,}: ...{snippet}...")

        if count > 15:
            res.append(f"\n... 剩余 {count - 15} 处已省略，可使用 get 操作提取完整内容")

        return ToolResult(output="\n".join(res))

    def _do_get(
            self,
            wc: WarmContent,
            ref_id: str,
            offset: int,
            limit: int,
            line_mode: bool
    ) -> ToolResult:
        content = wc.content
        total = wc.char_count
        if offset >= total:
            return ToolResult(
                output=f"错误: offset={offset} 超出内容范围（总长: {total:,} 字符）"
            )

        end = min(offset + limit, total)
        chunk = content[offset:end]

        if line_mode:
            lines = chunk.splitlines()
            line_start = wc.get_line_at_offset(offset)
            chunk = "\n".join([
                f"{line_start + i:4d} | {line}"
                for i, line in enumerate(lines)
            ])

        header = f"[{ref_id}] 内容提取"
        info = f"范围: {offset:,} - {end:,} / 总计: {total:,} 字符"
        progress = f"进度: {end / total * 100:.1f}%"

        output = f"{header}\n{info} | {progress}\n{'─' * 60}\n{chunk}\n{'─' * 60}"

        if end < total:
            remaining = total - end
            output += f"\n未完，剩余 {remaining:,} 字符"
            output += f"\n继续读取: context_retrieve(action='get', ref_id='{ref_id}', offset={end})"
        else:
            output += "\n已读取完毕"

        return ToolResult(output=output, skip_compression=True)
