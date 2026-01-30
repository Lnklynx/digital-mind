"""
Exa Search Tool - 专为 LLM 优化的搜索工具

使用 Exa 的神经搜索技术，返回高质量的搜索结果和完整内容。
"""

import time
from typing import Optional

import httpx

from src._infrastructure.config import get_settings
from .search_common import (
    BaseSearchProvider,
    SearchResult,
    SearchResponse,
    SearchDepth,
    SimpleCache,
    logger,
)
from ..context import ToolResult
from ..core.tool import Tool


# ============================================================================
# Exa Provider
# ============================================================================

class ExaProvider(BaseSearchProvider):
    """Exa 搜索引擎实现 - 基于神经网络的搜索引擎"""

    API_URL = "https://api.exa.ai/search"

    # SearchDepth 映射到 Exa 的 type
    DEPTH_MAPPING = {
        SearchDepth.ULTRA_FAST: "fast",
        SearchDepth.FAST: "fast",
        SearchDepth.BASIC: "auto",
        SearchDepth.ADVANCED: "deep",
    }

    # 支持的分类
    CATEGORIES = [
        "company", "research paper", "news", "pdf",
        "github", "tweet", "personal site", "financial report", "people"
    ]

    def __init__(self, timeout: float = 10.0):
        super().__init__(name="exa", priority=0, timeout=timeout)
        self.api_key = get_settings().exa_api_key
        if not self.api_key:
            logger.warning("[Exa] 未配置 API Key，provider 不可用")

    def is_available(self) -> bool:
        return (
                self.api_key is not None
                and self.health.status.value != "unavailable"
        )

    async def search(
            self,
            query: str,
            max_results: int = 10,
            search_depth: SearchDepth = SearchDepth.BASIC,
            **kwargs
    ) -> SearchResponse:
        if not self.is_available():
            raise Exception("Exa provider 不可用：缺少 API Key")

        start_time = time.time()

        # 构建请求参数
        payload = {
            "query": query,
            "type": self.DEPTH_MAPPING[search_depth],
            "numResults": min(max_results, 100),
        }

        # 内容选项
        contents = {}

        # 文本内容
        if kwargs.get("include_text", True):
            text_options = kwargs.get("text_options", {})
            if text_options:
                contents["text"] = text_options
            else:
                contents["text"] = True

        # Highlights
        if kwargs.get("include_highlights", False):
            highlights_config = {
                "numSentences": kwargs.get("highlights_sentences", 1),
                "highlightsPerUrl": kwargs.get("highlights_per_url", 1),
            }
            if "highlights_query" in kwargs:
                highlights_config["query"] = kwargs["highlights_query"]
            contents["highlights"] = highlights_config

        # Summary
        if kwargs.get("include_summary", False):
            summary_config = {}
            if "summary_query" in kwargs:
                summary_config["query"] = kwargs["summary_query"]
            contents["summary"] = summary_config

        # Livecrawl
        if kwargs.get("livecrawl"):
            contents["livecrawl"] = kwargs["livecrawl"]

        # Subpages
        if kwargs.get("subpages", 0) > 0:
            contents["subpages"] = kwargs["subpages"]
            if "subpage_target" in kwargs:
                contents["subpageTarget"] = kwargs["subpage_target"]

        # Extras
        if kwargs.get("include_links", False) or kwargs.get("include_images", False):
            extras = {}
            if kwargs.get("include_links"):
                extras["links"] = kwargs.get("num_links", 1)
            if kwargs.get("include_images"):
                extras["imageLinks"] = kwargs.get("num_images", 1)
            contents["extras"] = extras

        if contents:
            payload["contents"] = contents

        # 过滤选项
        if "category" in kwargs and kwargs["category"] in self.CATEGORIES:
            payload["category"] = kwargs["category"]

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

        # Context 选项
        if kwargs.get("context"):
            if isinstance(kwargs["context"], dict):
                payload["context"] = kwargs["context"]
            else:
                payload["context"] = True

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.API_URL,
                    json=payload,
                    headers={
                        "x-api-key": self.api_key,
                        "Content-Type": "application/json"
                    }
                )
                response.raise_for_status()
                data = response.json()

                # 解析结果
                results = []
                for item in data.get("results", []):
                    result = SearchResult(
                        title=item.get("title", ""),
                        url=item.get("url", ""),
                        snippet=item.get("text", "")[:500] if item.get("text") else "",
                        content=item.get("text", ""),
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
                        }
                    )
                    results.append(result)

                response_time = time.time() - start_time
                self.record_success(response_time)

                return SearchResponse(
                    query=query,
                    results=results,
                    provider=self.name,
                    response_time=response_time,
                    metadata={
                        "request_id": data.get("requestId"),
                        "search_type": data.get("searchType"),
                        "context": data.get("context"),
                        "cost_dollars": data.get("costDollars"),
                    }
                )

        except httpx.HTTPStatusError as e:
            self.record_failure()
            raise Exception(self.format_api_error(e))
        except Exception as e:
            self.record_failure()
            raise Exception(f"Exa 搜索失败: {str(e)}")


# ============================================================================
# Exa Search Tool
# ============================================================================

class ExaSearchTool(Tool):
    """Exa Search Tool - 基于神经网络的搜索工具

    使用 Exa 的神经搜索技术，返回高质量的搜索结果和完整内容。
    """

    name = "exa_search"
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
- Finding website links only (use web_search instead)
- Simple keyword searches (use web_search instead)

This tool uses Exa API which has usage-based pricing."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query. Use natural language for best results with neural search."
            },
            "max_results": {
                "type": "integer",
                "description": "Number of search results to return. Default 10, maximum 100.",
                "default": 10,
                "minimum": 1,
                "maximum": 100
            },
            "search_depth": {
                "type": "string",
                "description": "Search depth: fast (streamlined), basic (auto, recommended), advanced (deep with query expansion)",
                "enum": ["fast", "basic", "advanced"],
                "default": "basic"
            },
            "category": {
                "type": "string",
                "description": "Filter by content category",
                "enum": ["company", "research paper", "news", "pdf", "github", "tweet", "personal site", "financial report", "people"]
            },
            "include_text": {
                "type": "boolean",
                "description": "Include full page text. Default True.",
                "default": True
            },
            "include_highlights": {
                "type": "boolean",
                "description": "Include LLM-identified relevant snippets. Default False.",
                "default": False
            },
            "include_summary": {
                "type": "boolean",
                "description": "Include LLM-generated summary. Default False.",
                "default": False
            },
            "use_cache": {
                "type": "boolean",
                "description": "Use cached results if available. Default True.",
                "default": True
            }
        },
        "required": ["query"]
    }

    def __init__(self):
        self.provider = ExaProvider()
        self.cache = SimpleCache(ttl=3600)  # 1 小时缓存

    def _format_unavailable_message(self) -> str:
        """格式化不可用消息"""
        return (
            "exa_search 不可用: 未配置 API Key\n\n"
            "请设置环境变量: export EXA_API_KEY='your-api-key'\n"
            "或使用其他搜索工具：\n"
            "- web_search: 传统搜索\n"
            "- tavily_search: AI 答案搜索\n"
            "- you_search: 统一搜索"
        )

    def _format_error_message(self, error: Exception) -> str:
        """格式化错误消息"""
        return (
            f"搜索失败: {str(error)}\n\n"
            f"提示: 如果 Exa 不可用，可以使用 web_search 或 tavily_search 工具"
        )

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
            **kwargs
    ) -> ToolResult:
        # 1. 参数验证
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        # 2. 可用性检查
        if not self.provider.is_available():
            return ToolResult(output=self._format_unavailable_message())

        # 3. 参数验证
        max_results = min(max(1, max_results), 100)
        try:
            depth = SearchDepth(search_depth)
        except ValueError:
            depth = SearchDepth.BASIC

        logger.info(f"[ExaSearchTool] 开始搜索: query='{query}', depth={depth.value}")

        # 尝试从缓存获取
        if use_cache:
            cached = self.cache.get(
                query, max_results,
                search_depth=depth,
                category=category,
                include_text=include_text,
                include_highlights=include_highlights,
                include_summary=include_summary,
                **kwargs
            )
            if cached:
                logger.info(f"[ExaSearchTool] 使用缓存结果")
                return ToolResult(output=self._format_response(cached))

        # 执行搜索
        try:
            response = await self.provider.search(
                query=query,
                max_results=max_results,
                search_depth=depth,
                category=category,
                include_text=include_text,
                include_highlights=include_highlights,
                include_summary=include_summary,
                **kwargs
            )

            # 缓存结果
            if use_cache:
                self.cache.set(
                    query, max_results, response,
                    search_depth=depth,
                    category=category,
                    include_text=include_text,
                    include_highlights=include_highlights,
                    include_summary=include_summary,
                    **kwargs
                )

            return ToolResult(output=self._format_response(response))

        except Exception as e:
            logger.error(f"[ExaSearchTool] 搜索失败: {str(e)}")
            return ToolResult(output=self._format_error_message(e))

    def _format_response(self, response: SearchResponse) -> str:
        """格式化搜索响应"""
        lines = []

        # 标题
        cache_tag = " [缓存]" if response.cached else ""
        search_type = response.metadata.get("search_type", "auto")
        lines.append(
            f"🔍 Exa 搜索结果 ({len(response.results)} 条) - "
            f"类型: {search_type} - "
            f"耗时: {response.response_time:.2f}s{cache_tag}\n"
        )

        # 成本信息（如果有）
        if response.metadata.get("cost_dollars"):
            cost = response.metadata["cost_dollars"]
            if isinstance(cost, dict) and "total" in cost:
                lines.append(f"💰 成本: ${cost['total']:.4f}\n")

        # 详细结果
        if response.results:
            lines.append("📚 搜索结果:\n")
            for i, result in enumerate(response.results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")

                if result.score > 0:
                    lines.append(f"   相关度: {result.score:.2f}")

                if result.published_date:
                    lines.append(f"   发布日期: {result.published_date}")

                if result.metadata.get("author"):
                    author = result.metadata["author"]
                    if len(author) > 100:
                        author = author[:100] + "..."
                    lines.append(f"   作者: {author}")

                # Summary
                if result.metadata.get("summary"):
                    lines.append(f"   摘要: {result.metadata['summary']}")

                # Highlights
                if result.metadata.get("highlights"):
                    highlights = result.metadata["highlights"]
                    if highlights:
                        lines.append(f"   关键片段:")
                        for j, highlight in enumerate(highlights[:3], 1):
                            lines.append(f"     {j}. {highlight}")

                # Content preview
                if result.content:
                    content_preview = result.content[:300]
                    if len(result.content) > 300:
                        content_preview += "..."
                    lines.append(f"   内容预览: {content_preview}")

                lines.append("")

        # Context（如果有）
        if response.metadata.get("context"):
            lines.append("📄 上下文字符串:")
            context = response.metadata["context"]
            if len(context) > 500:
                lines.append(f"{context[:500]}...")
            else:
                lines.append(context)
            lines.append("")

        # 元数据
        if response.metadata.get("request_id"):
            lines.append(f"Request ID: {response.metadata['request_id']}")

        return "\n".join(lines)
