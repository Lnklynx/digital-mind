"""
You.com Search Tool - 统一的 Web 和 News 搜索工具

提供 LLM 优化的搜索结果，支持实时爬取完整内容。
"""

import time
from typing import Optional

import httpx

from src._infrastructure.config import get_settings

from ...context import ToolResult
from ...core.tool import Tool
from .search_common import (
    SearchResponse,
    SearchResult,
    SimpleCache,
    deduplicate_results,
    format_search_error,
    format_unavailable_message,
    logger,
    truncate_content,
)


class YouSearchTool(Tool):
    """You.com Search Tool - 统一的 Web 和 News 搜索工具"""

    name = "search_you"
    description = """Search the internet using You.com's unified search API and get LLM-ready results from both web and news sources.

This tool automatically returns both web pages and news articles relevant to your query, with query-relevant text snippets.

Use cases:
- Get comprehensive results from both web and news sources in one call
- Search for current events and news with web context
- Get LLM-ready snippets highlighting relevant passages
- Optionally livecrawl pages for full content

Features:
- Unified web + news results
- Query-relevant snippets (text excerpts highlighting relevant passages)
- Real-time livecrawling for full page content (HTML or Markdown)
- Freshness filtering (day, week, month, year, or date range)
- Country and language filtering
- Content moderation (safesearch)

DO NOT use this tool for:
- Getting AI-generated answers (use search_tavily instead)
- Academic research with categories (use search_exa instead)
- Simple link lists without snippets (use search_web instead)

This tool uses You.com API which requires an API key."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query. Can include search operators to refine results."},
            "max_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 20},
            "freshness": {"type": "string", "enum": ["day", "week", "month", "year"]},
            "livecrawl": {"type": "string", "enum": ["web", "news", "all"]},
            "livecrawl_format": {"type": "string", "enum": ["html", "markdown"], "default": "markdown"},
            "country": {"type": "string"},
            "language": {"type": "string"},
            "use_cache": {"type": "boolean", "default": True},
        },
        "required": ["query"],
    }

    API_URL = "https://ydc-index.io/v1/search"

    def __init__(self):
        self.api_key = get_settings().search_tools.you_api_key
        self.cache = SimpleCache(ttl=3600)

    async def execute(
            self,
            query: str = "",
            max_results: int = 10,
            freshness: Optional[str] = None,
            livecrawl: Optional[str] = None,
            livecrawl_format: str = "markdown",
            country: Optional[str] = None,
            language: Optional[str] = None,
            use_cache: bool = True,
            **kwargs,
    ) -> ToolResult:
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        if not self.api_key:
            return ToolResult(output=format_unavailable_message(
                "search_you", "YOU_API_KEY",
                ["search_web: 传统搜索", "search_tavily: AI 答案搜索", "search_exa: 神经搜索"],
            ))

        max_results = min(max(1, max_results), 20)
        search_params = {
            "freshness": freshness,
            "livecrawl": livecrawl,
            "livecrawl_formats": livecrawl_format,
            "country": country,
            "language": language,
        }
        search_params = {k: v for k, v in search_params.items() if v is not None}

        logger.info(f"[search_you] query='{query}'")

        if use_cache:
            cached = self.cache.get(query, max_results, **search_params)
            if cached:
                return ToolResult(output=self._format_response(cached))

        try:
            response = await self._search(query, max_results, **search_params, **kwargs)
            if use_cache:
                self.cache.set(query, max_results, response, **search_params)
            return ToolResult(output=self._format_response(response))
        except Exception as e:
            logger.error(f"[search_you] 搜索失败: {e}")
            return ToolResult(output=format_search_error(e, ["search_web", "search_tavily", "search_exa"]))

    async def _search(self, query: str, max_results: int, **kwargs) -> SearchResponse:
        start = time.time()
        params = {"query": query, "count": min(max_results, 20)}
        for k in ("freshness", "offset", "country", "language", "safesearch"):
            if k in kwargs and kwargs[k] is not None:
                params[k] = kwargs[k]
        if kwargs.get("livecrawl"):
            params["livecrawl"] = kwargs["livecrawl"]
            if "livecrawl_formats" in kwargs:
                params["livecrawl_formats"] = kwargs["livecrawl_formats"]

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                self.API_URL,
                params=params,
                headers={"X-API-Key": self.api_key},
            )
            resp.raise_for_status()
            data = resp.json()

        results = []
        web_results = data.get("results", {}).get("web", [])
        for item in web_results:
            snippets = item.get("snippets", [])
            snippet_text = " ".join(snippets) if snippets else item.get("description", "")
            contents = item.get("contents", {})
            full_content = contents.get("markdown", "") or contents.get("html", "")
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=snippet_text[:500] if snippet_text else "",
                content=full_content,
                published_date=item.get("page_age"),
                favicon=item.get("favicon_url"),
                metadata={
                    "type": "web",
                    "snippets": snippets,
                    "thumbnail_url": item.get("thumbnail_url"),
                    "authors": item.get("authors", []),
                },
            ))

        news_results = data.get("results", {}).get("news", [])
        for item in news_results:
            contents = item.get("contents", {})
            full_content = contents.get("markdown", "") or contents.get("html", "")
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=(item.get("description", "") or "")[:500],
                content=full_content,
                published_date=item.get("page_age"),
                metadata={"type": "news", "thumbnail_url": item.get("thumbnail_url")},
            ))

        results = truncate_content(deduplicate_results(results))
        meta = data.get("metadata", {})

        return SearchResponse(
            query=query,
            results=results,
            provider="you",
            response_time=time.time() - start,
            metadata={
                "search_uuid": meta.get("search_uuid"),
                "latency": meta.get("latency"),
                "web_count": len(web_results),
                "news_count": len(news_results),
            },
        )

    def _format_response(self, r: SearchResponse) -> str:
        lines = []
        cache_tag = " [缓存]" if r.cached else ""
        web_count = r.metadata.get("web_count", 0)
        news_count = r.metadata.get("news_count", 0)
        lines.append(f"🔍 You.com 搜索结果 - Web: {web_count} 条, News: {news_count} 条 - 耗时: {r.response_time:.2f}s{cache_tag}\n")

        if not r.results:
            lines.append(f"未找到与 '{r.query}' 相关的结果")
            return "\n".join(lines)

        web_results = [x for x in r.results if x.metadata.get("type") == "web"]
        news_results = [x for x in r.results if x.metadata.get("type") == "news"]

        if web_results:
            lines.append("📄 Web 结果:\n")
            for i, result in enumerate(web_results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.metadata.get("snippets"):
                    for j, s in enumerate(result.metadata["snippets"][:2], 1):
                        lines.append(f"     • {s}")
                if result.content:
                    lines.append(f"   完整内容: {result.content[:200]}{'...' if len(result.content) > 200 else ''}")
                if result.metadata.get("authors"):
                    lines.append(f"   作者: {', '.join(result.metadata['authors'][:3])}")
                lines.append("")

        if news_results:
            lines.append("📰 News 结果:\n")
            for i, result in enumerate(news_results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.published_date:
                    lines.append(f"   发布时间: {result.published_date}")
                if result.snippet:
                    lines.append(f"   摘要: {result.snippet}")
                if result.content:
                    lines.append(f"   完整内容: {result.content[:200]}{'...' if len(result.content) > 200 else ''}")
                lines.append("")

        if r.metadata.get("search_uuid"):
            lines.append(f"Search UUID: {r.metadata['search_uuid']}")
        return "\n".join(lines)
