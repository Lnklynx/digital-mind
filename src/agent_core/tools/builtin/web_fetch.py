"""URL content fetch tool"""
import httpx

from ..core.tool import Tool
from ..context import ToolResult
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class UrlFetchTool(Tool):
    """Fetch URL content"""

    name = "url_fetch"
    description = (
        "Fetch and read content from a URL. "
        "Supports web pages (extracts text) and plain text files."
    )
    parameters = {
        "type": "object",
        "properties": {
            "url": {
                "type": "string",
                "description": "The URL to fetch"
            },
            "max_length": {
                "type": "integer",
                "description": "Maximum content length to return"
            }
        },
        "required": ["url"]
    }

    async def execute(
            self,
            url: str = "",
            max_length: int = 8000,
            **kwargs
    ) -> ToolResult:
        if not url.strip():
            return ToolResult(output="错误: URL 不能为空")

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        logger.info(f"[UrlFetchTool] url='{url}' max_length={max_length}")

        try:
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                response = await client.get(url, headers={
                    "User-Agent": "Mozilla/5.0 (compatible; NotesBot/1.0)"
                })
                response.raise_for_status()

            content_type = response.headers.get("content-type", "")
            raw_content = response.text

            # 如果是 HTML，提取文本
            if "text/html" in content_type:
                text = self._extract_text_from_html(raw_content)
            else:
                text = raw_content

            # 截断
            if len(text) > max_length:
                text = text[:max_length] + f"\n\n... (内容已截断，共 {len(raw_content)} 字符)"

            return ToolResult(output=f"URL: {url}\n\n{text}")

        except httpx.HTTPStatusError as e:
            return ToolResult(output=f"HTTP 错误 {e.response.status_code}: {url}")
        except httpx.TimeoutException:
            return ToolResult(output=f"请求超时: {url}")
        except Exception as e:
            logger.error(f"[UrlFetchTool] 获取失败: {e}", exc_info=True)
            return ToolResult(output=f"获取失败: {str(e)}")

    def _extract_text_from_html(self, html: str) -> str:
        """从 HTML 提取纯文本"""
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")

            # 移除脚本和样式
            for tag in soup(["script", "style", "nav", "footer", "header"]):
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
