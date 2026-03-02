"""
Tavily Search Tool - 专为 LLM Agent 优化的搜索工具

专注于获取问题的答案和深度内容，而非链接列表。
"""

import time

import httpx

from src._infrastructure.config import get_settings

from ...context import ToolResult
from ...core.tool import Tool
from .search_common import (
    SearchDepth,
    SearchResponse,
    SearchResult,
    SimpleCache,
    deduplicate_results,
    format_result_header,
    format_search_error,
    format_unavailable_message,
    logger,
    truncate_content,
)

DEPTH_MAP = {
    "ultra_fast": "ultra-fast",
    "fast": "fast",
    "basic": "basic",
    "advanced": "advanced",
}


class TavilySearchTool(Tool):
    """Tavily Search Tool - 专为 LLM Agent 优化的搜索工具"""

    name = "search_tavily"
    description = """Search the internet and get AI-generated answers with full content using Tavily.

This tool is optimized for LLM agents and returns integrated answers and complete content, not just link lists.

Use cases:
- Get direct answers to questions (e.g., "What is quantum computing?")
- Get in-depth content and explanations (e.g., "Explain how React hooks work")
- Search for latest news with AI summaries (e.g., "Latest AI developments in 2026")
- Compare and analyze topics (e.g., "Compare Python vs JavaScript")

Features:
- AI-generated answers to your queries
- Full webpage content (not just snippets)
- Image search support
- Multiple search depths (ultra_fast, fast, basic, advanced)
- Time range filtering
- Domain filtering

DO NOT use this tool for:
- Finding website links (use search_web instead)
- Getting a list of resources (use search_web instead)

This tool uses Tavily API which costs 1-2 API credits per search."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The question or topic to search for. Be specific and clear."},
            "max_results": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
            "search_depth": {"type": "string", "enum": ["ultra_fast", "fast", "basic", "advanced"], "default": "basic"},
            "include_answer": {"type": "boolean", "default": True},
            "include_images": {"type": "boolean", "default": False},
            "topic": {"type": "string", "enum": ["general", "news", "finance"], "default": "general"},
            "time_range": {"type": "string", "enum": ["day", "week", "month", "year"]},
            "use_cache": {"type": "boolean", "default": True},
        },
        "required": ["query"],
    }

    API_URL = "https://api.tavily.com/search"

    def __init__(self):
        self.api_key = get_settings().search_tools.tavily_api_key
        self.cache = SimpleCache(ttl=3600)

    async def execute(
            self,
            query: str = "",
            max_results: int = 5,
            search_depth: str = "basic",
            include_answer: bool = True,
            include_images: bool = False,
            use_cache: bool = True,
            **kwargs,
    ) -> ToolResult:
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        if not self.api_key:
            return ToolResult(output=format_unavailable_message(
                "search_tavily", "TAVILY_API_KEY",
                ["search_web: 传统搜索", "search_exa: 神经搜索", "search_you: 统一搜索"],
            ))

        max_results = min(max(1, max_results), 20)
        depth = SearchDepth(search_depth) if search_depth in ("ultra_fast", "fast", "basic", "advanced") else SearchDepth.BASIC
        depth_val = DEPTH_MAP.get(depth.value, "basic")

        logger.info(f"[search_tavily] query='{query}', depth={depth_val}")

        if use_cache:
            cached = self.cache.get(
                query, max_results,
                search_depth=depth_val, include_answer=include_answer,
                **kwargs,
            )
            if cached:
                return ToolResult(output=self._format_response(cached))

        try:
            response = await self._search(
                query, max_results, depth_val, include_answer, include_images,
                **kwargs,
            )
            if use_cache:
                self.cache.set(
                    query, max_results, response,
                    search_depth=depth_val, include_answer=include_answer,
                    **kwargs,
                )
            return ToolResult(output=self._format_response(response))
        except Exception as e:
            logger.error(f"[search_tavily] 搜索失败: {e}")
            return ToolResult(output=format_search_error(e, ["search_web"]))

    async def _search(
            self,
            query: str,
            max_results: int,
            depth_val: str,
            include_answer: bool,
            include_images: bool,
            **kwargs,
    ) -> SearchResponse:
        start = time.time()
        payload = {
            "query": query,
            "search_depth": depth_val,
            "max_results": min(max_results, 20),
            "include_answer": include_answer,
            "include_raw_content": kwargs.get("include_raw_content", True),
            "include_images": include_images,
            "include_image_descriptions": kwargs.get("include_image_descriptions", False),
            "include_favicon": kwargs.get("include_favicon", False),
        }
        for k in ("topic", "time_range", "start_date", "end_date", "include_domains", "exclude_domains", "country"):
            if k in kwargs:
                payload[k] = kwargs[k]

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                self.API_URL,
                json=payload,
                headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data.get("results", []):
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=item.get("content", ""),
                content=item.get("content", ""),
                score=item.get("score", 0.0),
                raw_content=item.get("raw_content"),
                favicon=item.get("favicon"),
            ))
        results = truncate_content(deduplicate_results(results))

        return SearchResponse(
            query=query,
            results=results,
            answer=data.get("answer"),
            images=data.get("images", []),
            provider="tavily",
            response_time=time.time() - start,
            metadata={
                "auto_parameters": data.get("auto_parameters"),
                "request_id": data.get("request_id"),
            },
        )

    def _format_response(self, r: SearchResponse) -> str:
        lines = []
        lines.append(format_result_header("🔍", "Tavily 搜索结果", len(r.results), r.response_time, r.cached))
        if r.answer:
            lines.append("=" * 60)
            lines.append("📝 AI 答案:")
            lines.append("=" * 60)
            lines.append(r.answer)
            lines.append("=" * 60)
            lines.append("")
        if r.results:
            lines.append("📚 详细来源:\n")
            for i, result in enumerate(r.results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.score > 0:
                    lines.append(f"   相关度: {result.score:.2f}")
                if result.content:
                    lines.append(f"   内容: {result.content[:300]}{'...' if len(result.content) > 300 else ''}")
                lines.append("")
        if r.images:
            lines.append(f"🖼️  相关图片 ({len(r.images)} 张):")
            for img in r.images[:5]:
                url = img.get("url", "")
                desc = img.get("description", "")
                lines.append(f"   - {desc}: {url}" if desc else f"   - {url}")
            lines.append("")
        if r.metadata.get("request_id"):
            lines.append(f"Request ID: {r.metadata['request_id']}")
        return "\n".join(lines)
