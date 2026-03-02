"""
Web Search Tool - 传统网页搜索

返回链接列表（标题、URL、摘要），使用 SerpAPI。
"""

import time

import httpx

from src._infrastructure.config import get_settings

from ...context import ToolResult
from ...core.tool import Tool
from .search_common import (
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


class WebSearchTool(Tool):
    """传统网页搜索 - 返回链接列表"""

    name = "search_web"
    description = """Search the internet and get a list of relevant websites and resources.

This tool returns a list of search results (title, URL, snippet), not full content or answers.

Use cases:
- Find relevant websites and resources
- Search for documentation
- Look up articles and blogs
- Get a list of sources to explore

DO NOT use for: Getting direct answers (use search_tavily) or full content (use search_tavily)."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search keywords. Use specific, clear keywords."},
            "max_results": {"type": "integer", "default": 5, "minimum": 1, "maximum": 20},
            "use_cache": {"type": "boolean", "default": True},
        },
        "required": ["query"],
    }

    API_URL = "https://serpapi.com/search"

    def __init__(self):
        self.api_key = get_settings().search_tools.serpapi_key
        self.cache = SimpleCache(ttl=3600)

    async def execute(
            self,
            query: str = "",
            max_results: int = 5,
            use_cache: bool = True,
            **kwargs,
    ) -> ToolResult:
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        if not self.api_key:
            return ToolResult(output=format_unavailable_message(
                "search_web", "SERPAPI_KEY",
                ["search_tavily: AI 答案搜索", "search_exa: 神经搜索", "search_you: 统一搜索"],
            ))

        max_results = min(max(1, max_results), 20)
        logger.info(f"[search_web] query='{query}'")

        if use_cache:
            cached = self.cache.get(query, max_results, **kwargs)
            if cached:
                return ToolResult(output=self._format_response(cached))

        try:
            response = await self._search(query, max_results, **kwargs)
            if use_cache:
                self.cache.set(query, max_results, response, **kwargs)
            return ToolResult(output=self._format_response(response))
        except Exception as e:
            logger.error(f"[search_web] 搜索失败: {e}")
            return ToolResult(output=format_search_error(
                e, ["search_tavily: AI 答案搜索", "search_exa: 神经搜索"],
            ))

    async def _search(self, query: str, max_results: int, **kwargs) -> SearchResponse:
        start = time.time()
        params = {
            "engine": kwargs.get("engine", "google"),
            "q": query,
            "api_key": self.api_key,
            "num": min(max_results, 100),
        }
        for k in ("location", "gl", "hl", "start", "safe", "no_cache"):
            if k in kwargs:
                params[k] = kwargs[k]

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(self.API_URL, params=params)
            resp.raise_for_status()
            data = resp.json()

        meta = data.get("search_metadata", {})
        if meta.get("status") == "Error":
            raise Exception(data.get("error", "Unknown error"))

        results = []
        for item in data.get("organic_results", [])[:max_results]:
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("link", ""),
                snippet=item.get("snippet", ""),
                metadata={
                    "position": item.get("position"),
                    "displayed_link": item.get("displayed_link"),
                    "favicon": item.get("favicon"),
                },
            ))

        results = truncate_content(deduplicate_results(results))
        info = data.get("search_information", {})

        return SearchResponse(
            query=query,
            results=results,
            provider="serpapi",
            response_time=time.time() - start,
            metadata={
                "search_id": meta.get("id"),
                "engine": params["engine"],
                "total_results": info.get("total_results"),
                "knowledge_graph": data.get("knowledge_graph"),
                "related_questions": (data.get("related_questions") or [])[:3],
            },
        )

    def _format_response(self, r: SearchResponse) -> str:
        lines = []
        lines.append(format_result_header(
            "🔗", "搜索结果", len(r.results), r.response_time, r.cached,
            f"Provider: {r.provider}",
        ))
        if not r.results:
            lines.append(f"未找到与 '{r.query}' 相关的结果")
        else:
            for i, result in enumerate(r.results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.snippet:
                    lines.append(f"   摘要: {result.snippet}")
                lines.append("")
        lines.append("💡 提示: 如果需要答案或完整内容，请使用 search_tavily")
        return "\n".join(lines)
