"""
Web Search Tool - 传统网页搜索工具

返回搜索结果列表（标题、URL、摘要），专注于快速获取链接列表。
"""

import os
import time
from typing import Optional, List, Dict, Any

import httpx

from ..core.tool import Tool
from ..context import ToolResult
from .search_common import (
    BaseSearchProvider,
    SearchResult,
    SearchResponse,
    ProviderStatus,
    SimpleCache,
    ContentProcessor,
    logger,
)


# ============================================================================
# SerpAPI Provider
# ============================================================================

class SerpAPIProvider(BaseSearchProvider):
    """SerpAPI 搜索引擎实现 - 支持多个搜索引擎的商业 API"""

    API_URL = "https://serpapi.com/search"

    # 支持的搜索引擎
    SUPPORTED_ENGINES = [
        "google", "bing", "yahoo", "duckduckgo", "baidu",
        "yandex", "naver", "google_scholar", "google_news"
    ]

    def __init__(
            self,
            api_key: Optional[str] = None,
            engine: str = "google",
            priority: int = 1,
            timeout: float = 5.0
    ):
        super().__init__(name="serpapi", priority=priority, timeout=timeout)
        self.api_key = api_key or os.getenv("SERPAPI_KEY")
        self.engine = engine if engine in self.SUPPORTED_ENGINES else "google"
        if not self.api_key:
            logger.warning("[SerpAPI] 未配置 API Key，provider 不可用")

    def is_available(self) -> bool:
        return (
                self.api_key is not None
                and self.health.status != ProviderStatus.UNAVAILABLE
        )

    async def search(
            self,
            query: str,
            max_results: int = 10,
            **kwargs
    ) -> SearchResponse:
        if not self.is_available():
            raise Exception("SerpAPI provider 不可用：缺少 API Key")

        start_time = time.time()

        # 构建请求参数
        params = {
            "engine": kwargs.get("engine", self.engine),
            "q": query,
            "api_key": self.api_key,
            "num": min(max_results, 100),  # Google 最多 100 个结果
        }

        # 可选参数
        if "location" in kwargs:
            params["location"] = kwargs["location"]
        if "gl" in kwargs:  # 国家代码
            params["gl"] = kwargs["gl"]
        if "hl" in kwargs:  # 语言代码
            params["hl"] = kwargs["hl"]
        if "start" in kwargs:  # 分页
            params["start"] = kwargs["start"]
        if "safe" in kwargs:  # 安全搜索
            params["safe"] = kwargs["safe"]
        if "no_cache" in kwargs:  # 强制获取新结果
            params["no_cache"] = kwargs["no_cache"]

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(
                    self.API_URL,
                    params=params
                )
                response.raise_for_status()
                data = response.json()

                # 检查搜索状态
                search_metadata = data.get("search_metadata", {})
                if search_metadata.get("status") == "Error":
                    raise Exception(f"SerpAPI 错误: {data.get('error', 'Unknown error')}")

                # 解析 organic_results（自然搜索结果）
                results = []
                organic_results = data.get("organic_results", [])

                for item in organic_results[:max_results]:
                    result = SearchResult(
                        title=item.get("title", ""),
                        url=item.get("link", ""),
                        snippet=item.get("snippet", ""),
                        metadata={
                            "position": item.get("position"),
                            "displayed_link": item.get("displayed_link"),
                            "favicon": item.get("favicon"),
                            "source": item.get("source"),
                        }
                    )
                    results.append(result)

                response_time = time.time() - start_time
                self.record_success(response_time)

                # 提取额外信息
                search_info = data.get("search_information", {})
                knowledge_graph = data.get("knowledge_graph")
                related_questions = data.get("related_questions", [])

                return SearchResponse(
                    query=query,
                    results=results,
                    provider=self.name,
                    response_time=response_time,
                    metadata={
                        "search_id": search_metadata.get("id"),
                        "engine": params["engine"],
                        "total_results": search_info.get("total_results"),
                        "time_taken": search_info.get("time_taken_displayed"),
                        "knowledge_graph": knowledge_graph,
                        "related_questions": related_questions[:3] if related_questions else [],
                    }
                )

        except httpx.HTTPStatusError as e:
            self.record_failure()
            raise Exception(self.format_api_error(e))
        except Exception as e:
            self.record_failure()
            raise Exception(f"SerpAPI 搜索失败: {str(e)}")


# ============================================================================
# Provider Manager
# ============================================================================

class ProviderManager:
    """管理多个搜索 Provider，实现降级策略"""

    def __init__(self, providers: List[BaseSearchProvider], enable_cache: bool = True):
        # 按优先级排序
        self.providers = sorted(providers, key=lambda p: p.priority)
        self.cache = SimpleCache() if enable_cache else None
        self.processor = ContentProcessor()

    async def search(
            self,
            query: str,
            max_results: int = 5,
            use_cache: bool = True,
            **kwargs
    ) -> SearchResponse:
        """执行搜索，自动降级"""

        # 1. 尝试从缓存获取
        if use_cache and self.cache:
            cached = self.cache.get(query, max_results, **kwargs)
            if cached:
                return cached

        # 2. 按优先级尝试每个 provider
        last_error = None
        for provider in self.providers:
            if not provider.is_available():
                logger.debug(f"[ProviderManager] {provider.name} 不可用，跳过")
                continue

            try:
                logger.info(f"[ProviderManager] 尝试使用 {provider.name}")
                response = await provider.search(
                    query=query,
                    max_results=max_results,
                    **kwargs
                )

                # 3. 处理内容
                response.results = self.processor.deduplicate_results(response.results)
                response.results = self.processor.truncate_content(response.results)

                # 4. 缓存结果
                if use_cache and self.cache:
                    self.cache.set(query, max_results, response, **kwargs)

                logger.info(
                    f"[ProviderManager] 搜索成功: provider={provider.name}, "
                    f"results={len(response.results)}, time={response.response_time:.2f}s"
                )
                return response

            except Exception as e:
                last_error = e
                logger.warning(f"[ProviderManager] {provider.name} 失败: {str(e)}")
                continue

        # 所有 provider 都失败
        raise Exception(f"所有搜索引擎均不可用: {str(last_error)}")

    def get_provider_status(self) -> Dict[str, Dict[str, Any]]:
        """获取所有 provider 的状态"""
        status = {}
        for provider in self.providers:
            status[provider.name] = {
                "priority": provider.priority,
                "status": provider.health.status.value,
                "success_rate": provider.health.success_rate,
                "avg_response_time": provider.health.avg_response_time,
                "success_count": provider.health.success_count,
                "failure_count": provider.health.failure_count,
            }
        return status


# ============================================================================
# Web Search Tool
# ============================================================================

class WebSearchTool(Tool):
    """Web Search Tool - 传统网页搜索工具

    返回搜索结果列表（标题、URL、摘要），专注于快速获取链接列表。
    """

    name = "search_web"
    description = """Search the internet and get a list of relevant websites and resources.

This tool returns a list of search results (title, URL, snippet), not full content or answers.

Use cases:
- Find relevant websites and resources (e.g., "Find Python tutorial websites")
- Search for documentation (e.g., "Search for React documentation")
- Look up articles and blogs (e.g., "Find articles about machine learning")
- Get a list of sources to explore (e.g., "Look up official Python docs")

Features:
- Fast and lightweight
- Returns link lists with titles and snippets
- Multiple search engines: SearXNG (free, privacy-focused) and SerpAPI (paid, more stable)
- Automatic fallback between providers
- Supports Google, Bing, Yahoo, DuckDuckGo, Baidu and more (via SerpAPI)

DO NOT use this tool for:
- Getting direct answers to questions (use search_tavily instead)
- Getting full webpage content (use search_tavily instead)

If you need answers or full content, use search_tavily tool instead."""

    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Search keywords or question. Use specific, clear keywords for better results."
            },
            "max_results": {
                "type": "integer",
                "description": "Number of search results to return. Default 5, maximum 20.",
                "default": 5,
                "minimum": 1,
                "maximum": 20
            },
            "language": {
                "type": "string",
                "description": "Search language. Default 'all' for all languages.",
                "default": "all"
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
        # 初始化 providers
        # 优先级：SearXNG (0, 免费) > SerpAPI (1, 付费但更稳定)
        providers = [
            SerpAPIProvider(priority=1),  # 需要 SERPAPI_KEY
        ]
        self.manager = ProviderManager(providers, enable_cache=True)

    def _format_unavailable_message(self) -> str:
        """格式化不可用消息"""
        return (
            "search_web 不可用: 未配置 API Key\n\n"
            "请设置环境变量: export SERPAPI_KEY='your-api-key'\n"
            "或使用其他搜索工具：\n"
            "- search_tavily: AI 答案搜索\n"
            "- search_exa: 神经搜索\n"
            "- search_you: 统一搜索"
        )

    def _format_error_message(self, error: Exception) -> str:
        """格式化错误消息"""
        return (
            f"搜索失败: {str(error)}\n\n"
            f"Provider 状态:\n{self._format_provider_status()}\n\n"
            f"提示: 如果需要获取答案而非链接列表，可以使用 search_tavily 工具"
        )

    async def execute(
            self,
            query: str = "",
            max_results: int = 5,
            language: str = "all",
            use_cache: bool = True,
            **kwargs
    ) -> ToolResult:
        # 1. 参数验证
        if not query.strip():
            return ToolResult(output="错误: 搜索关键词不能为空")

        # 2. 可用性检查
        if not any(p.is_available() for p in self.manager.providers):
            return ToolResult(output=self._format_unavailable_message())

        # 3. 参数验证
        max_results = min(max(1, max_results), 20)

        logger.info(f"[WebSearchTool] 开始搜索: query='{query}'")

        # 4. 执行搜索
        try:
            response = await self.manager.search(
                query=query,
                max_results=max_results,
                language=language,
                use_cache=use_cache,
                **kwargs
            )
            return ToolResult(output=self._format_response(response))

        except Exception as e:
            logger.error(f"[WebSearchTool] 搜索失败: {str(e)}")
            return ToolResult(output=self._format_error_message(e))

    def _format_response(self, response: SearchResponse) -> str:
        """格式化搜索响应"""
        lines = []

        # 标题
        cache_tag = " [缓存]" if response.cached else ""
        lines.append(
            f"🔗 搜索结果 ({len(response.results)} 条) - "
            f"Provider: {response.provider} - "
            f"耗时: {response.response_time:.2f}s{cache_tag}\n"
        )

        # 搜索结果列表
        if not response.results:
            lines.append(f"未找到与 '{response.query}' 相关的结果")
        else:
            for i, result in enumerate(response.results, 1):
                lines.append(f"{i}. {result.title}")
                lines.append(f"   URL: {result.url}")
                if result.snippet:
                    lines.append(f"   摘要: {result.snippet}")
                lines.append("")

        # 提示
        lines.append("💡 提示: 如果需要获取答案或完整内容，请使用 search_tavily 工具")

        return "\n".join(lines)

    def _format_provider_status(self) -> str:
        """格式化 provider 状态"""
        status = self.manager.get_provider_status()
        lines = []
        for name, info in status.items():
            lines.append(
                f"  - {name}: {info['status']} "
                f"(成功率: {info['success_rate']:.1%}, "
                f"平均响应: {info['avg_response_time']:.2f}s)"
            )
        return "\n".join(lines)
