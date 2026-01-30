"""知识库检索工具"""
from ..core.tool import Tool
from ..context import ToolExecutionContext, ToolResult
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class KnowledgeBaseSearchTool(Tool):
    """知识库检索工具（根据 scope 自动选择检索范围）"""

    name = "kb_search"
    description = """Search for relevant information in the knowledge base or documents.

Use cases:
- Find user-saved notes and documents
- Retrieve historical conversations and knowledge points
- Search for content related to specific topics
- Get contextually relevant background information

Features:
- Intelligent retrieval based on semantic similarity
- Automatically determines search scope based on context
- Supports multiple retrieval modes (documents, knowledge base, global)
- Returns relevance scores"""

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search query text. Can be keywords, questions, or descriptive text. The system will return the most relevant content based on semantic similarity. Example: 'Python async programming' or 'how to optimize database query performance'"
            },
            "top_k": {
                "type": "integer",
                "description": "Number of results to return. Default 5, recommended range 3-20. Fewer results are more precise, more results provide broader coverage",
                "default": 5,
                "minimum": 1,
                "maximum": 50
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
        from src.knowledge.infrastructure.engine.retriever import get_retrieval_service

        # 从 context 获取检索范围
        search_scope = (ctx.search_scope if ctx else None) or {}
        mode = search_scope.get("mode", "auto")

        logger.info(f"[KnowledgeSearchTool] query='{query}' mode={mode} search_scope={search_scope}")

        try:
            retrieval_service = get_retrieval_service()

            # 根据 mode 选择正确的 ID 列表
            if mode == "documents":
                doc_ids = search_scope.get("document_ids", [])
                results = await retrieval_service.search(query=query, doc_ids=doc_ids, top_k=top_k)
            elif mode == "knowledge_base":
                kb_ids = search_scope.get("kb_ids", [])
                results = await retrieval_service.search(query=query, kb_ids=kb_ids, top_k=top_k)
            else:  # auto / all / 其他
                results = await retrieval_service.search(query=query, top_k=top_k)

            formatted = [
                {
                    "content": res.content,
                    "score": res.score,
                    "metadata": res.metadata,
                    "source_id": res.document_id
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
