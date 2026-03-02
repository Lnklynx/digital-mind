"""
Exa Search Tool - 专为 LLM 优化的神经搜索

使用 Exa 的神经搜索技术，返回高质量结果和完整内容。
"""

import time
from typing import Optional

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
    "fast": "fast",
    "basic": "auto",
    "advanced": "deep",
}
CATEGORIES = [
    "company", "research paper", "news", "pdf",
    "github", "tweet", "personal site", "financial report", "people",
]


class ExaSearchTool(Tool):
    """Exa Search Tool - 基于神经网络的搜索工具"""

    name = "search_exa"
    description = """Search the internet using Exa's neural search technology and get high-quality results with full content.

This tool uses embeddings-based search to find the most relevant results and returns complete webpage content.

Use cases:
- Find high-quality research papers and articles
- Search for specific types of content (companies, GitHub repos, PDFs, etc.)
- Get detailed content with highlights and summaries
- Find similar content to a given topic

Features:
- Neural search with embeddings
- Multiple search types (neural, fast, auto, deep)
- Category filtering (research paper, news, company, GitHub, etc.)
- Full text content with highlights
- LLM-generated summaries
- Real-time crawling options
- Subpage crawling

DO NOT use this tool for:
- Finding website links only (use search_web instead)
- Simple keyword searches (use search_web instead)

This tool uses Exa API which has usage-based pricing."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "The search query. Use natural language for best results with neural search."},
            "max_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 100},
            "search_depth": {"type": "string", "enum": ["fast", "basic", "advanced"], "default": "basic"},
            "category": {"type": "string", "enum": CATEGORIES},
            "include_text": {"type": "boolean", "default": True},
            "include_highlights": {"type": "boolean", "default": False},
            "include_summary": {"type": "boolean", "default": False},
            "use_cache": {"type": "boolean", "default": True},
        },
        "required": ["query"],
    }

    API_URL = "https://api.exa.ai/search"

    def __init__(self):
        self.api_key = get_settings().search_tools.exa_api_key
        self.cache = SimpleCache(ttl=3600)

    async def execute(
            self,
            query: str = "",
            max_results: int = 10,
            search_depth: str = "basic",
            category: Optional[str] = None,
            include_text: bool = True,
            include_highlights: bool = False,
            include_summary: bool = False,
            use_cache: bool = True,
            **kwargs,
    ) -> ToolResult:
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        if not self.api_key:
            return ToolResult(output=format_unavailable_message(
                "search_exa", "EXA_API_KEY",
                ["search_web: 传统搜索", "search_tavily: AI 答案搜索", "search_you: 统一搜索"],
            ))

        max_results = min(max(1, max_results), 100)
        depth = SearchDepth(search_depth) if search_depth in ("fast", "basic", "advanced") else SearchDepth.BASIC
        depth_type = DEPTH_MAP.get(depth.value, "auto")

        logger.info(f"[search_exa] query='{query}', depth={depth_type}")

        if use_cache:
            cached = self.cache.get(
                query, max_results,
                search_depth=depth_type, category=category,
                include_text=include_text, include_highlights=include_highlights, include_summary=include_summary,
                **kwargs,
            )
            if cached:
                return ToolResult(output=self._format_response(cached))

        try:
            response = await self._search(
                query, max_results, depth_type, category,
                include_text, include_highlights, include_summary,
                **kwargs,
            )
            if use_cache:
                self.cache.set(
                    query, max_results, response,
                    search_depth=depth_type, category=category,
                    include_text=include_text, include_highlights=include_highlights, include_summary=include_summary,
                    **kwargs,
                )
            return ToolResult(output=self._format_response(response))
        except Exception as e:
            logger.error(f"[search_exa] 搜索失败: {e}")
            return ToolResult(output=format_search_error(e, ["search_web", "search_tavily"]))

    async def _search(
            self,
            query: str,
            max_results: int,
            depth_type: str,
            category: Optional[str],
            include_text: bool,
            include_highlights: bool,
            include_summary: bool,
            **kwargs,
    ) -> SearchResponse:
        start = time.time()
        payload = {
            "query": query,
            "type": depth_type,
            "numResults": min(max_results, 100),
        }

        contents = {}
        if include_text:
            contents["text"] = kwargs.get("text_options") or True
        if include_highlights:
            contents["highlights"] = {
                "numSentences": kwargs.get("highlights_sentences", 1),
                "highlightsPerUrl": kwargs.get("highlights_per_url", 1),
            }
            if "highlights_query" in kwargs:
                contents["highlights"]["query"] = kwargs["highlights_query"]
        if include_summary:
            contents["summary"] = kwargs.get("summary_query") or {}
        if kwargs.get("livecrawl"):
            contents["livecrawl"] = kwargs["livecrawl"]
        if kwargs.get("subpages", 0) > 0:
            contents["subpages"] = kwargs["subpages"]
            if "subpage_target" in kwargs:
                contents["subpageTarget"] = kwargs["subpage_target"]
        if kwargs.get("include_links") or kwargs.get("include_images"):
            extras = {}
            if kwargs.get("include_links"):
                extras["links"] = kwargs.get("num_links", 1)
            if kwargs.get("include_images"):
                extras["imageLinks"] = kwargs.get("num_images", 1)
            contents["extras"] = extras
        if contents:
            payload["contents"] = contents

        if category and category in CATEGORIES:
            payload["category"] = category
        if "include_domains" in kwargs:
            payload["includeDomains"] = kwargs["include_domains"]
        if "exclude_domains" in kwargs:
            payload["excludeDomains"] = kwargs["exclude_domains"]
        if "start_published_date" in kwargs:
            payload["startPublishedDate"] = kwargs["start_published_date"]
        if "end_published_date" in kwargs:
            payload["endPublishedDate"] = kwargs["end_published_date"]
        if "start_crawl_date" in kwargs:
            payload["startCrawlDate"] = kwargs["start_crawl_date"]
        if "end_crawl_date" in kwargs:
            payload["endCrawlDate"] = kwargs["end_crawl_date"]
        if "include_text_filter" in kwargs:
            payload["includeText"] = kwargs["include_text_filter"]
        if "exclude_text_filter" in kwargs:
            payload["excludeText"] = kwargs["exclude_text_filter"]
        if kwargs.get("context"):
            payload["context"] = kwargs["context"] if isinstance(kwargs["context"], dict) else True

        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                self.API_URL,
                json=payload,
                headers={"x-api-key": self.api_key, "Content-Type": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()

        results = []
        for item in data.get("results", []):
            text = item.get("text", "")
            results.append(SearchResult(
                title=item.get("title", ""),
                url=item.get("url", ""),
                snippet=text[:500] if text else "",
                content=text,
                score=item.get("score", 0.0),
                published_date=item.get("publishedDate"),
                favicon=item.get("favicon"),
                metadata={
                    "id": item.get("id"),
                    "author": item.get("author"),
                    "image": item.get("image"),
                    "highlights": item.get("highlights", []),
                    "highlight_scores": item.get("highlightScores", []),
                    "summary": item.get("summary"),
                },
            ))

        results = truncate_content(deduplicate_results(results))
        return SearchResponse(
            query=query,
            results=results,
            provider="exa",
            response_time=time.time() - start,
            metadata={
                "request_id": data.get("requestId"),
                "search_type": data.get("searchType"),
                "context": data.get("context"),
                "cost_dollars": data.get("costDollars"),
            },
        )

    def _format_response(self, r: SearchResponse) -> str:
        lines = []
        search_type = r.metadata.get("search_type", "auto")
        lines.append(format_result_header(
            "🔍", "Exa 搜索结果", len(r.results), r.response_time, r.cached,
            f"类型: {search_type}",
        ))
        if r.metadata.get("cost_dollars"):
            cost = r.metadata["cost_dollars"]
            if isinstance(cost, dict) and "total" in cost:
                lines.append(f"💰 成本: ${cost['total']:.4f}\n")
        if r.results:
            lines.append("📚 搜索结果:\n")
            for i, result in enumerate(r.results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.score > 0:
                    lines.append(f"   相关度: {result.score:.2f}")
                if result.published_date:
                    lines.append(f"   发布日期: {result.published_date}")
                if result.metadata.get("author"):
                    author = result.metadata["author"]
                    lines.append(f"   作者: {author[:100]}{'...' if len(author) > 100 else ''}")
                if result.metadata.get("summary"):
                    lines.append(f"   摘要: {result.metadata['summary']}")
                if result.metadata.get("highlights"):
                    for j, h in enumerate(result.metadata["highlights"][:3], 1):
                        lines.append(f"   关键片段 {j}: {h}")
                if result.content:
                    lines.append(f"   内容预览: {result.content[:300]}{'...' if len(result.content) > 300 else ''}")
                lines.append("")
        if r.metadata.get("context"):
            ctx = r.metadata["context"]
            lines.append("📄 上下文字符串:")
            lines.append(f"{ctx[:500]}..." if len(ctx) > 500 else ctx)
            lines.append("")
        if r.metadata.get("request_id"):
            lines.append(f"Request ID: {r.metadata['request_id']}")
        return "\n".join(lines)
