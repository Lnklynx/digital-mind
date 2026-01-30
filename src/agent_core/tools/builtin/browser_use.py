"""
浏览器自动化工具

允许 Agent 在沙箱环境中使用 Playwright 进行网页自动化操作
"""

import json
import re
from typing import Optional
from urllib.parse import urlparse

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult

logger = get_logger(__name__)

# 禁止访问的内网地址模式
BLOCKED_HOST_PATTERNS = [
    r"^localhost$",
    r"^127\.",
    r"^10\.",
    r"^172\.(1[6-9]|2[0-9]|3[0-1])\.",
    r"^192\.168\.",
    r"^0\.0\.0\.0$",
    r"^::1$",
    r"^fe80:",
]


def is_internal_url(url: str) -> bool:
    """检查 URL 是否指向内网地址"""
    try:
        parsed = urlparse(url)
        host = parsed.hostname or ""
        for pattern in BLOCKED_HOST_PATTERNS:
            if re.match(pattern, host, re.IGNORECASE):
                return True
        return False
    except Exception:
        return True


# Playwright 脚本模板
PLAYWRIGHT_SCRIPT_TEMPLATE = '''
import asyncio
import json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={{"width": 1280, "height": 720}}
        )
        page = await context.new_page()

        # 加载之前的状态（URL）
        state_file = "/tmp/browser_state.json"
        try:
            with open(state_file, "r") as f:
                state = json.load(f)
                if state.get("url"):
                    await page.goto(state["url"], wait_until="domcontentloaded", timeout=30000)
        except:
            state = {{}}

        result = {{"success": True, "data": None, "error": None}}
        try:
            {action_code}
        except Exception as e:
            result["success"] = False
            result["error"] = str(e)

        # 保存状态
        state["url"] = page.url
        with open(state_file, "w") as f:
            json.dump(state, f)

        await browser.close()
        print(json.dumps(result, ensure_ascii=False))

asyncio.run(main())
'''


class BrowserUseTool(Tool):
    """浏览器自动化工具

    允许 Agent 在沙箱中使用 Playwright 进行网页自动化操作
    """

    name = "automate_browser"
    description = """Automate web browser operations using Playwright in a sandbox environment.

Supported actions:
- navigate: Navigate to a URL
- screenshot: Take a screenshot of the page or element
- click: Click on an element
- type: Type text into an input field
- get_text: Extract text content from an element
- get_html: Get HTML content of an element
- wait: Wait for an element to appear
- evaluate: Execute JavaScript code

Use cases:
- Web scraping and data extraction
- Automated form filling
- Taking screenshots of web pages
- Testing web interactions

Limitations:
- Cannot access internal/private network addresses
- Default timeout is 30 seconds
- Screenshots are uploaded to storage and return a preview URL"""

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "description": "The action to perform",
                "enum": [
                    "navigate",
                    "screenshot",
                    "click",
                    "type",
                    "get_text",
                    "get_html",
                    "wait",
                    "evaluate",
                ],
            },
            "url": {
                "type": "string",
                "description": "URL to navigate to (required for 'navigate' action)",
            },
            "selector": {
                "type": "string",
                "description": "CSS selector for element operations (required for click, type, get_text, get_html, wait; optional for screenshot)",
            },
            "text": {
                "type": "string",
                "description": "Text to type (required for 'type' action)",
            },
            "script": {
                "type": "string",
                "description": "JavaScript code to execute (required for 'evaluate' action)",
            },
            "full_page": {
                "type": "boolean",
                "description": "Whether to take a full page screenshot (default: true)",
                "default": True,
            },
            "timeout": {
                "type": "integer",
                "description": "Timeout in seconds (default: 30)",
                "default": 30,
                "minimum": 5,
                "maximum": 120,
            },
        },
        "required": ["action"],
    }

    def __init__(
            self,
            conversation_id: str,
    ):
        """初始化浏览器自动化工具

        Args:
            conversation_id: 会话ID
        """
        self.conversation_id = conversation_id

    async def execute(
            self,
            action: str,
            url: Optional[str] = None,
            selector: Optional[str] = None,
            text: Optional[str] = None,
            script: Optional[str] = None,
            full_page: bool = True,
            timeout: int = 30,
            **kwargs,
    ) -> ToolResult:
        """执行浏览器自动化操作

        Args:
            action: 操作类型
            url: 导航 URL
            selector: CSS 选择器
            text: 输入文本
            script: JavaScript 代码
            full_page: 是否全页截图
            timeout: 超时时间（秒）

        Returns:
            ToolResult: 执行结果
        """
        handler = getattr(self, f"_handle_{action}", None)
        if not handler:
            return ToolResult(output=f"未知操作: {action}")

        return await handler(
            url=url,
            selector=selector,
            text=text,
            script=script,
            full_page=full_page,
            timeout=timeout,
        )

    async def _execute_playwright_script(
            self, action_code: str, timeout: int = 60
    ) -> dict:
        """在沙箱中执行 Playwright 脚本

        Args:
            action_code: 要执行的操作代码
            timeout: 超时时间（秒）

        Returns:
            dict: 执行结果 {"success": bool, "data": any, "error": str}
        """
        # 处理 action_code 的缩进：模板中 {action_code} 位于 try 块内，需要 12 个空格缩进
        indent = "            "  # 12 spaces
        lines = action_code.strip().split("\n")
        indented_lines = [lines[0]] + [indent + line if line.strip() else line for line in lines[1:]]
        indented_action_code = "\n".join(indented_lines)

        script = PLAYWRIGHT_SCRIPT_TEMPLATE.format(action_code=indented_action_code)

        # 使用 heredoc 方式执行多行脚本
        command = f"python3 << 'PLAYWRIGHT_EOF'\n{script}\nPLAYWRIGHT_EOF"

        sandbox_service = await SandboxCompositionRoot.get_service()
        result = await sandbox_service.execute_in_session(
            conversation_id=self.conversation_id,
            command=command,
            timeout=timeout,
            allow_network=True,
        )

        if not result.success:
            return {
                "success": False,
                "data": None,
                "error": result.error or result.stderr or "执行失败",
            }

        # 解析输出中的 JSON 结果
        try:
            # 从 stdout 中提取最后一行 JSON
            stdout = result.stdout.strip()
            if stdout:
                lines = stdout.split("\n")
                for line in reversed(lines):
                    line = line.strip()
                    if line.startswith("{") and line.endswith("}"):
                        return json.loads(line)
            return {"success": False, "data": None, "error": "无法解析执行结果"}
        except json.JSONDecodeError as e:
            return {"success": False, "data": None, "error": f"JSON 解析错误: {e}"}

    async def _handle_navigate(
            self, url: Optional[str] = None, timeout: int = 30, **kwargs
    ) -> ToolResult:
        """处理导航操作"""
        if not url:
            return ToolResult(output="错误: navigate 操作需要提供 url 参数")

        if is_internal_url(url):
            return ToolResult(output="错误: 不允许访问内网地址")

        # 确保 URL 有协议
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        action_code = f'''
await page.goto("{url}", wait_until="domcontentloaded", timeout={timeout * 1000})
result["data"] = {{"url": page.url, "title": await page.title()}}
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            return ToolResult(
                output=f"导航成功\nURL: {data.get('url', url)}\n标题: {data.get('title', '未知')}"
            )
        else:
            return ToolResult(output=f"导航失败: {exec_result['error']}")

    async def _handle_screenshot(
            self,
            selector: Optional[str] = None,
            full_page: bool = True,
            timeout: int = 30,
            **kwargs,
    ) -> ToolResult:
        """处理截图操作"""
        screenshot_path = "/tmp/screenshot.png"

        if selector:
            # 元素截图
            action_code = f'''
element = await page.wait_for_selector("{selector}", timeout={timeout * 1000})
if element:
    await element.screenshot(path="{screenshot_path}")
    result["data"] = {{"path": "{screenshot_path}", "type": "element"}}
else:
    result["success"] = False
    result["error"] = "元素未找到: {selector}"
'''
        else:
            # 页面截图
            full_page_str = "True" if full_page else "False"
            action_code = f'''
await page.screenshot(path="{screenshot_path}", full_page={full_page_str})
result["data"] = {{"path": "{screenshot_path}", "type": "page", "full_page": {full_page_str}}}
'''

        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if not exec_result["success"]:
            return ToolResult(output=f"截图失败: {exec_result['error']}")

        # 读取截图文件并上传到存储
        try:
            sandbox_service = await SandboxCompositionRoot.get_service()
            screenshot_bytes = await sandbox_service.read_file_from_session(
                conversation_id=self.conversation_id,
                path=screenshot_path,
            )

            # 上传到存储
            from src._infrastructure.storage import get_storage
            from src.resource.application.resource_service import resource_service

            storage = get_storage()
            storage_key = storage.generate_key(None, "screenshot.png")
            storage.put_object(storage_key, screenshot_bytes, "image/png")

            # 创建资源记录
            resource = await resource_service.create_resource(
                storage_key=storage_key,
                filename="screenshot.png",
                content_type="image/png",
                size=len(screenshot_bytes),
            )

            # 获取预览 URL
            preview_url = resource_service.get_preview_url(resource)

            return ToolResult(
                output=f"截图成功\n预览链接: {preview_url}",
                ref_id=resource.file_id,
                skip_compression=True,
            )

        except Exception as e:
            logger.error(f"截图上传失败: {e}")
            return ToolResult(output=f"截图上传失败: {str(e)}")

    async def _handle_click(
            self, selector: Optional[str] = None, timeout: int = 30, **kwargs
    ) -> ToolResult:
        """处理点击操作"""
        if not selector:
            return ToolResult(output="错误: click 操作需要提供 selector 参数")

        action_code = f'''
await page.click("{selector}", timeout={timeout * 1000})
result["data"] = {{"selector": "{selector}", "clicked": True}}
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            return ToolResult(output=f"点击成功: {selector}")
        else:
            return ToolResult(output=f"点击失败: {exec_result['error']}")

    async def _handle_type(
            self,
            selector: Optional[str] = None,
            text: Optional[str] = None,
            timeout: int = 30,
            **kwargs,
    ) -> ToolResult:
        """处理输入操作"""
        if not selector:
            return ToolResult(output="错误: type 操作需要提供 selector 参数")
        if not text:
            return ToolResult(output="错误: type 操作需要提供 text 参数")

        # 转义文本中的特殊字符
        escaped_text = text.replace("\\", "\\\\").replace('"', '\\"')

        action_code = f'''
await page.fill("{selector}", "{escaped_text}", timeout={timeout * 1000})
result["data"] = {{"selector": "{selector}", "text": "{escaped_text}"}}
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            return ToolResult(output=f"输入成功: 在 {selector} 中输入了文本")
        else:
            return ToolResult(output=f"输入失败: {exec_result['error']}")

    async def _handle_wait(
            self, selector: Optional[str] = None, timeout: int = 30, **kwargs
    ) -> ToolResult:
        """处理等待操作"""
        if not selector:
            return ToolResult(output="错误: wait 操作需要提供 selector 参数")

        action_code = f'''
element = await page.wait_for_selector("{selector}", timeout={timeout * 1000})
result["data"] = {{"selector": "{selector}", "found": element is not None}}
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            return ToolResult(output=f"等待成功: 元素 {selector} 已出现")
        else:
            return ToolResult(output=f"等待失败: {exec_result['error']}")

    async def _handle_get_text(
            self, selector: Optional[str] = None, timeout: int = 30, **kwargs
    ) -> ToolResult:
        """处理获取文本操作"""
        if not selector:
            return ToolResult(output="错误: get_text 操作需要提供 selector 参数")

        action_code = f'''
element = await page.wait_for_selector("{selector}", timeout={timeout * 1000})
if element:
    text_content = await element.text_content()
    result["data"] = {{"selector": "{selector}", "text": text_content}}
else:
    result["success"] = False
    result["error"] = "元素未找到: {selector}"
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            text = data.get("text", "")
            return ToolResult(output=f"获取文本成功:\n{text}")
        else:
            return ToolResult(output=f"获取文本失败: {exec_result['error']}")

    async def _handle_get_html(
            self, selector: Optional[str] = None, timeout: int = 30, **kwargs
    ) -> ToolResult:
        """处理获取 HTML 操作"""
        if not selector:
            return ToolResult(output="错误: get_html 操作需要提供 selector 参数")

        action_code = f'''
element = await page.wait_for_selector("{selector}", timeout={timeout * 1000})
if element:
    html_content = await element.inner_html()
    result["data"] = {{"selector": "{selector}", "html": html_content}}
else:
    result["success"] = False
    result["error"] = "元素未找到: {selector}"
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            html = data.get("html", "")
            # 截断过长的 HTML
            if len(html) > 10000:
                html = html[:10000] + "\n... (内容已截断)"
            return ToolResult(output=f"获取 HTML 成功:\n{html}")
        else:
            return ToolResult(output=f"获取 HTML 失败: {exec_result['error']}")

    async def _handle_evaluate(
            self, script: Optional[str] = None, timeout: int = 30, **kwargs
    ) -> ToolResult:
        """处理执行 JavaScript 操作"""
        if not script:
            return ToolResult(output="错误: evaluate 操作需要提供 script 参数")

        # 转义脚本中的特殊字符
        escaped_script = script.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

        action_code = f'''
js_result = await page.evaluate("{escaped_script}")
result["data"] = {{"result": js_result}}
'''
        exec_result = await self._execute_playwright_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            js_result = data.get("result")
            if js_result is not None:
                result_str = json.dumps(js_result, ensure_ascii=False, indent=2)
            else:
                result_str = "undefined"
            return ToolResult(output=f"JavaScript 执行成功:\n{result_str}")
        else:
            return ToolResult(output=f"JavaScript 执行失败: {exec_result['error']}")


__all__ = ["BrowserUseTool"]
