"""URL content fetch tool with intelligent content extraction"""
import httpx

from ..core.tool import Tool
from ..context import ToolResult
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

# 安全限制常量
MAX_DOWNLOAD_SIZE = 5 * 1024 * 1024  # 5MB
HARD_LIMIT_CHARS = 50_000  # 50KB 字符
ALLOWED_CONTENT_TYPES = ["text/html", "text/plain"]


class WebFetchTool(Tool):
    """Fetch URL content with intelligent extraction"""

    name = "web_fetch"
    description = """Fetch and read content from a specified URL with intelligent content extraction.

Use cases:
- Read web articles and blog content
- Get API documentation and technical docs
- Download plain text file content
- Extract key information from web pages

Features:
- Intelligent main content extraction (removes ads, navigation, sidebars)
- Preserves document structure (headings, lists, code blocks)
- Outputs Markdown format for better readability
- Smart truncation at paragraph boundaries
- Extracts page metadata (title, author, date)
- 30-second timeout protection"""

    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "URL address to fetch content from. Supports http:// and https:// protocols. If protocol is omitted, https:// will be added automatically."
            },
            "extract_content": {
                "type": "boolean",
                "description": "Whether to intelligently extract main content (removes ads, navigation, sidebars). Set False to return raw HTML/text. Default True",
                "default": True
            },
            "truncate": {
                "type": "boolean",
                "description": "Whether to truncate content to max_length. Default False (return full content)",
                "default": False
            },
            "max_length": {
                "type": "integer",
                "description": "Maximum characters when truncate=True. Default 8000",
                "default": 8000,
                "minimum": 100,
                "maximum": 50000
            },
            "output_format": {
                "type": "string",
                "description": "Output format when extract_content=True: 'markdown' (preserves structure) or 'txt' (plain text)",
                "enum": ["markdown", "txt"],
                "default": "markdown"
            },
            "include_links": {
                "type": "boolean",
                "description": "Whether to preserve links when extract_content=True. Default True",
                "default": True
            }
        },
        "required": ["url"]
    }

    async def execute(
            self,
            url: str = "",
            extract_content: bool = True,
            truncate: bool = False,
            max_length: int = 8000,
            output_format: str = "markdown",
            include_links: bool = True,
            **kwargs
    ) -> ToolResult:
        if not url.strip():
            return ToolResult(output="错误: URL 不能为空")

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        # 兼容 text -> txt
        if output_format == "text":
            output_format = "txt"

        logger.info(f"[WebFetchTool] url='{url}' extract={extract_content} truncate={truncate} max_length={max_length}")

        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                response = await client.get(url, headers={
                    "User-Agent": "Mozilla/5.0 (compatible; DigitalMindBot/1.0)"
                })
                response.raise_for_status()

            # 第一层防护：Content-Length 预检
            content_length = response.headers.get("content-length")
            if content_length:
                size_bytes = int(content_length)
                if size_bytes > MAX_DOWNLOAD_SIZE:
                    size_mb = size_bytes / (1024 * 1024)
                    return ToolResult(
                        output=f"错误: 文件过大 ({size_mb:.2f}MB)，超过 5MB 限制。"
                               f"建议使用其他方式获取内容或联系管理员调整限制。"
                    )

            # 第二层防护：Content-Type 限制
            content_type = response.headers.get("content-type", "")
            if not any(allowed in content_type for allowed in ALLOWED_CONTENT_TYPES):
                return ToolResult(
                    output=f"错误: 不支持的内容类型 '{content_type}'。\n"
                           f"仅支持 HTML (text/html) 和纯文本 (text/plain) 内容。\n"
                           f"PDF、图片、视频等文件类型不支持。"
                )

            # 第三层防护：流式下载保护（针对无 Content-Length 的响应）
            if not content_length:
                logger.info(f"[WebFetchTool] 响应无 Content-Length，使用流式下载")
                chunks = []
                total_size = 0
                async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as stream_client:
                    async with stream_client.stream("GET", url, headers={
                        "User-Agent": "Mozilla/5.0 (compatible; DigitalMindBot/1.0)"
                    }) as stream_response:
                        stream_response.raise_for_status()
                        async for chunk in stream_response.aiter_bytes():
                            total_size += len(chunk)
                            if total_size > MAX_DOWNLOAD_SIZE:
                                size_mb = total_size / (1024 * 1024)
                                return ToolResult(
                                    output=f"错误: 下载超过 5MB 限制（已下载 {size_mb:.2f}MB），已停止。"
                                )
                            chunks.append(chunk)
                raw_content = b"".join(chunks).decode("utf-8", errors="ignore")
            else:
                raw_content = response.text

            content_type = response.headers.get("content-type", "")
            metadata = {}

            # 根据参数决定是否提取内容
            if extract_content and "text/html" in content_type:
                content, metadata = self._extract_content(
                    raw_content,
                    output_format=output_format,
                    include_links=include_links
                )
            else:
                content = raw_content

            # 根据参数决定是否截断
            if truncate:
                content = self._smart_truncate(content, max_length)

            # 第四层防护：硬限制截断（安全保护）
            if len(content) > HARD_LIMIT_CHARS:
                logger.warning(f"[WebFetchTool] 内容超过硬限制 ({len(content)} > {HARD_LIMIT_CHARS})，强制截断")
                content = self._smart_truncate(content, HARD_LIMIT_CHARS)
                content += f"\n\n---\n[安全保护: 内容已强制截断至 {HARD_LIMIT_CHARS} 字符]"

            # 格式化输出
            output = self._format_output(url, content, metadata)
            return ToolResult(output=output)

        except httpx.HTTPStatusError as e:
            return ToolResult(output=f"HTTP 错误 {e.response.status_code}: {url}")
        except httpx.TimeoutException:
            return ToolResult(output=f"请求超时: {url}")
        except Exception as e:
            logger.error(f"[WebFetchTool] 获取失败: {e}", exc_info=True)
            return ToolResult(output=f"获取失败: {str(e)}")

    def _extract_content(
            self,
            html: str,
            output_format: str = "markdown",
            include_links: bool = True
    ) -> tuple[str, dict]:
        """智能提取网页主要内容

        Args:
            html: 原始 HTML 内容
            output_format: 输出格式 ("markdown" | "txt")
            include_links: 是否保留链接

        Returns:
            (content, metadata) - 提取的内容和元数据
        """
        try:
            import trafilatura
            from trafilatura.settings import use_config

            # 配置 trafilatura
            config = use_config()
            config.set("DEFAULT", "EXTRACTION_TIMEOUT", "30")

            # 提取主要内容
            content = trafilatura.extract(
                html,
                output_format=output_format,
                include_links=include_links,
                include_tables=True,
                include_images=False,
                favor_precision=True,
                config=config
            )

            # 提取元数据
            metadata_obj = trafilatura.extract_metadata(html)
            metadata = {}
            if metadata_obj:
                metadata = {
                    "title": metadata_obj.title,
                    "author": metadata_obj.author,
                    "date": metadata_obj.date,
                    "sitename": metadata_obj.sitename,
                }

            # 如果 trafilatura 提取失败，回退到基础方法
            if not content:
                content = self._fallback_extract(html)
            return content or "", metadata
        except ImportError:
            logger.warning("[WebFetchTool] trafilatura 未安装，使用回退方法")
            return self._fallback_extract(html), {}

    def _fallback_extract(self, html: str) -> str:
        """回退的 HTML 文本提取方法"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")

            # 移除噪音标签
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "advertisement"]):
                tag.decompose()

            # 获取文本
            text = soup.get_text(separator="\n", strip=True)

            # 清理多余空行
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            return "\n".join(lines)

        except ImportError:
            # 简单的正则清理
            import re
            text = re.sub(r'<script[^>]*>.*?</script>', '', html, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r'<[^>]+>', ' ', text)
            text = re.sub(r'\s+', ' ', text)
            return text.strip()

    def _smart_truncate(self, content: str, max_length: int) -> str:
        """智能截断，保留语义完整性

        按段落边界截断，避免切断句子或段落
        """
        if not content or len(content) <= max_length:
            return content

        original_length = len(content)

        # 按段落分割（双换行符）
        paragraphs = content.split("\n\n")

        result = []
        current_length = 0

        for para in paragraphs:
            para_length = len(para) + 2  # +2 for "\n\n"

            if current_length + para_length > max_length:
                # 如果当前段落会超出限制
                if not result:
                    # 如果还没有任何内容，至少保留第一段的部分
                    # 尝试在句子边界截断
                    truncated_para = self._truncate_at_sentence(para, max_length - 100)
                    result.append(truncated_para)
                break

            result.append(para)
            current_length += para_length

        truncated = "\n\n".join(result)

        # 添加截断提示
        if len(truncated) < original_length:
            truncated += f"\n\n---\n[内容已截断: 显示 {len(truncated)}/{original_length} 字符]"

        return truncated

    def _truncate_at_sentence(self, text: str, max_length: int) -> str:
        """在句子边界截断文本"""
        if len(text) <= max_length:
            return text

        # 查找最后一个句子结束符
        truncated = text[:max_length]

        # 尝试在句子边界截断
        sentence_endings = ['. ', '。', '！', '？', '! ', '? ', '\n']
        best_pos = -1

        for ending in sentence_endings:
            pos = truncated.rfind(ending)
            if pos > best_pos and pos > max_length * 0.5:  # 至少保留一半内容
                best_pos = pos + len(ending)

        if best_pos > 0:
            return truncated[:best_pos].rstrip() + "..."
        else:
            return truncated.rstrip() + "..."

    def _format_output(self, url: str, content: str, metadata: dict) -> str:
        """格式化为 Agent 友好的输出

        结构化元数据在前，主要内容保留 Markdown 格式
        """
        lines = []

        # 元数据区
        lines.append("## 页面信息")
        lines.append(f"- URL: {url}")

        if metadata.get("title"):
            lines.append(f"- 标题: {metadata['title']}")
        if metadata.get("sitename"):
            lines.append(f"- 来源: {metadata['sitename']}")
        if metadata.get("author"):
            lines.append(f"- 作者: {metadata['author']}")
        if metadata.get("date"):
            lines.append(f"- 日期: {metadata['date']}")

        lines.append("")
        lines.append("## 主要内容")
        lines.append("")

        if content:
            lines.append(content)
        else:
            lines.append("*未能提取到主要内容*")

        return "\n".join(lines)
