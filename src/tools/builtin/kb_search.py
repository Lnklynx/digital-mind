"""知识库检索工具"""
from ..core.tool import Tool
from ..context import ToolExecutionContext, ToolResult
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class KnowledgeBaseSearchTool(Tool):
    """知识库检索工具（根据 scope 自动选择检索范围）"""

    name = "kb_search"
    description = (
        "Search for relevant information in the knowledge base or documents. "
        "The search scope is automatically determined by the context."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query text"
            },
            "top_k": {
                "type": "integer",
                "description": "Number of results to return"
            }
        },
        "required": ["query"]
    }

    async def execute(
            self,
            query: str = "",
            top_k: int = 5,
            ctx: ToolExecutionContext | None = None,
            **kwargs
    ) -> ToolResult:
        from ...knowledge.infrastructure.engine.retriever import get_retrieval_service

        # 从 context 获取检索范围
        search_scope = (ctx.search_scope if ctx else None) or {}
        mode = search_scope.get("mode", "auto")

        logger.info(f"[KnowledgeSearchTool] query='{query}' mode={mode} search_scope={search_scope}")

        try:
            retrieval_service = get_retrieval_service()

            # 根据 mode 选择正确的 ID 列表
            if mode == "documents":
                doc_uids = search_scope.get("document_ids", [])
                results = await retrieval_service.search(query=query, doc_uids=doc_uids, top_k=top_k)
            elif mode == "knowledge_base":
                kb_uids = search_scope.get("kb_ids", [])
                results = await retrieval_service.search(query=query, kb_uids=kb_uids, top_k=top_k)
            else:  # auto / all / 其他
                results = await retrieval_service.search(query=query, top_k=top_k)

            formatted = [
                {
                    "content": res.content,
                    "score": res.score,
                    "metadata": res.metadata,
                    "source_id": res.document_uid
                }
                for res in results
            ]

            import json
            return ToolResult(
                output=json.dumps({"results": formatted, "count": len(formatted)}, ensure_ascii=False)
            )

        except Exception as e:
            logger.error(f"[KnowledgeSearchTool] Error: {e}", exc_info=True)
            return ToolResult(output=f"检索失败: {str(e)}")
