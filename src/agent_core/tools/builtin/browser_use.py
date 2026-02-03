"""浏览器自动化工具

允许 Agent 在沙箱环境中使用 Playwright 进行网页自动化操作。
优化：使用持久化浏览器 + CDP 连接，避免每次操作都重启浏览器。
"""

import json
import re
import time
import uuid
from typing import Optional

from urllib.parse import urlparse

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ..core.tool import Tool
from ..context import ToolResult, ToolExecutionContext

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


# CDP 连接的 Playwright 脚本模板（包含启动 Chrome 的逻辑）
CDP_SCRIPT_TEMPLATE = '''
import asyncio
import json
import subprocess
import time
import os
import glob
import sys

CDP_URL = "http://127.0.0.1:9222"
_perf = {{"start": time.time()}}

def _log_perf(stage):
    elapsed = time.time() - _perf["start"]
    print(f"[PERF] {{stage}}: {{elapsed:.2f}}s", file=sys.stderr)

def find_chrome():
    """查找 Playwright 安装的 Chrome"""
    pattern = "/ms-playwright/chromium-*/chrome-linux/chrome"
    matches = glob.glob(pattern)
    return matches[0] if matches else None

def start_chrome():
    """启动 Chrome 并等待 CDP 就绪"""
    import urllib.request
    import urllib.error

    # 检查是否已运行
    try:
        with urllib.request.urlopen(CDP_URL + "/json/version", timeout=1) as resp:
            if resp.status == 200:
                _log_perf("chrome_already_running")
                return True
    except:
        pass

    _log_perf("chrome_not_running_starting")

    # 查找 Chrome
    chrome_path = find_chrome()
    if not chrome_path:
        raise RuntimeError("Chrome not found in /ms-playwright")

    # 启动 Chrome
    cmd = [
        chrome_path,
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--disable-software-rasterizer",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--headless=new",
        "--remote-debugging-port=9222",
        "--remote-debugging-address=127.0.0.1",
        "--user-data-dir=/tmp/chrome-data",
        "about:blank",
    ]

    # 使用 Popen 启动，不等待完成
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,  # 创建新的进程组
    )

    # 等待 CDP 就绪
    for i in range(20):  # 最多等待 10 秒
        time.sleep(0.5)
        try:
            with urllib.request.urlopen(CDP_URL + "/json/version", timeout=1) as resp:
                if resp.status == 200:
                    _log_perf(f"chrome_started_after_{{i+1}}_attempts")
                    return True
        except:
            pass

    raise RuntimeError("Chrome CDP not ready after 10 seconds")

async def main():
    result = {{"success": True, "data": None, "error": None}}
    browser = None

    try:
        # 确保 Chrome 运行
        start_chrome()
        _log_perf("chrome_ready")

        from playwright.async_api import async_playwright
        _log_perf("playwright_imported")

        async with async_playwright() as p:
            try:
                # 连接到已运行的浏览器
                browser = await p.chromium.connect_over_cdp(CDP_URL)
                _log_perf("cdp_connected")

                # 获取或创建页面
                contexts = browser.contexts
                if contexts:
                    context = contexts[0]
                    pages = context.pages
                    page = pages[0] if pages else await context.new_page()
                else:
                    context = await browser.new_context(viewport={{"width": 1280, "height": 720}})
                    page = await context.new_page()
                _log_perf("page_ready")

                # 执行操作
                {action_code}
                _log_perf("action_done")

            except Exception as e:
                result["success"] = False
                result["error"] = str(e)
            finally:
                if browser:
                    # 断开连接但不关闭浏览器
                    await browser.close()
                    _log_perf("browser_closed")

    except Exception as e:
        result["success"] = False
        result["error"] = str(e)

    _log_perf("total")
    print(json.dumps(result, ensure_ascii=False))

asyncio.run(main())
'''


class BrowserUseTool(Tool):
    """浏览器自动化工具

    允许 Agent 在沙箱中使用 Playwright 进行网页自动化操作。
    使用持久化浏览器 + CDP 连接，性能更好。
    """

    name = "browser_use"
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
- search: Perform a search on Google/Baidu/Bing and extract results (composite action)
- fill_form: Fill multiple form fields and optionally submit (composite action)
- extract: Extract multiple data items from the page (composite action)
- batch: Execute multiple actions in sequence (composite action)

Use cases:
- Web scraping and data extraction
- Automated form filling
- Taking screenshots of web pages
- Testing web interactions

Composite actions (search, fill_form, extract, batch) reduce tool calls and improve performance.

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
                    "search",
                    "fill_form",
                    "extract",
                    "batch",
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
                "description": "Timeout in seconds (default: 10, max: 60). Use shorter timeout for faster failure and retry.",
                "default": 10,
                "minimum": 3,
                "maximum": 60,
            },
            "push_frame": {
                "type": "boolean",
                "description": "Whether to push browser frame after action (default depends on action type)",
            },
            # search action parameters
            "engine": {
                "type": "string",
                "description": "Search engine to use (for 'search' action)",
                "enum": ["google", "baidu", "bing"],
            },
            "query": {
                "type": "string",
                "description": "Search query (required for 'search' action)",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of search results to extract (default: 10)",
                "default": 10,
            },
            "extract_results": {
                "type": "boolean",
                "description": "Whether to extract search results (default: true)",
                "default": True,
            },
            # fill_form action parameters
            "fields": {
                "type": "array",
                "description": "Form fields to fill (for 'fill_form' action)",
                "items": {
                    "type": "object",
                    "properties": {
                        "selector": {"type": "string"},
                        "value": {"type": "string"},
                    },
                    "required": ["selector", "value"],
                },
            },
            "submit_selector": {
                "type": "string",
                "description": "Selector for submit button (optional for 'fill_form' action)",
            },
            "wait_after_submit": {
                "type": "string",
                "description": "Selector to wait for after submit (optional for 'fill_form' action)",
            },
            # extract action parameters
            "items": {
                "type": "array",
                "description": "Items to extract (for 'extract' action)",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "selector": {"type": "string"},
                        "type": {
                            "type": "string",
                            "enum": ["text", "html", "attribute", "list"],
                        },
                        "attr": {"type": "string"},
                    },
                    "required": ["name", "selector"],
                },
            },
            # batch action parameters
            "steps": {
                "type": "array",
                "description": "Steps to execute (for 'batch' action)",
                "items": {
                    "type": "object",
                    "properties": {
                        "action": {"type": "string"},
                        "selector": {"type": "string"},
                        "text": {"type": "string"},
                        "url": {"type": "string"},
                        "script": {"type": "string"},
                    },
                    "required": ["action"],
                },
            },
            "push_frame_strategy": {
                "type": "string",
                "description": "When to push frames in batch mode (default: 'last')",
                "enum": ["last", "all", "none"],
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
        self._current_task_id: Optional[str] = None
        self._browser_started: bool = False

    async def _ensure_browser_running(self) -> bool:
        """确保浏览器已在沙箱中运行

        Returns:
            bool: 浏览器是否正在运行
        """
        sandbox_service = await SandboxCompositionRoot.get_service()

        # 检查浏览器是否已运行
        check_result = await sandbox_service.execute_in_session(
            conversation_id=self.conversation_id,
            command="curl -s http://127.0.0.1:9222/json/version 2>/dev/null | grep -q webSocketDebuggerUrl && echo 'RUNNING' || echo 'NOT_RUNNING'",
            timeout=10,
        )

        if check_result.success and check_result.stdout and "RUNNING" in check_result.stdout:
            logger.debug("Chromium CDP 已可用")
            self._browser_started = True
            return True

        # 启动浏览器
        logger.info("在沙箱中启动 Chromium...")

        # 使用 nohup 确保进程不会被终止
        start_cmd = '''
# 杀掉可能存在的旧进程
pkill -f 'chrome.*remote-debugging-port' 2>/dev/null || true
sleep 1

# 查找 Chrome 路径
CHROME_PATH=$(ls /ms-playwright/chromium-*/chrome-linux/chrome 2>/dev/null | head -1)

if [ -z "$CHROME_PATH" ]; then
    echo "ERROR: Chrome not found"
    ls -la /ms-playwright/ 2>/dev/null
    exit 1
fi

echo "Using Chrome: $CHROME_PATH"

# 使用 nohup 启动 Chrome，确保进程不会被终止
nohup "$CHROME_PATH" \
    --no-sandbox \
    --disable-gpu \
    --disable-dev-shm-usage \
    --disable-software-rasterizer \
    --no-first-run \
    --no-default-browser-check \
    --disable-background-networking \
    --headless=new \
    --remote-debugging-port=9222 \
    --remote-debugging-address=127.0.0.1 \
    --user-data-dir=/tmp/chrome-data \
    about:blank > /tmp/chrome.log 2>&1 &

CHROME_PID=$!
echo "Chrome PID: $CHROME_PID"

# 等待 CDP 就绪
for i in 1 2 3 4 5 6 7 8 9 10; do
    sleep 0.5
    if curl -s http://127.0.0.1:9222/json/version 2>/dev/null | grep -q webSocketDebuggerUrl; then
        echo "SUCCESS: CDP ready"
        exit 0
    fi
done

echo "ERROR: CDP not ready after 5 seconds"
cat /tmp/chrome.log 2>/dev/null || echo "No log"
exit 1
'''

        start_result = await sandbox_service.execute_in_session(
            conversation_id=self.conversation_id,
            command=start_cmd,
            timeout=30,
        )

        logger.info(f"启动结果: {start_result.stdout}")
        if start_result.stderr:
            logger.debug(f"启动 stderr: {start_result.stderr}")

        if start_result.success and start_result.stdout and "SUCCESS" in start_result.stdout:
            logger.info("Chromium 启动成功")
            self._browser_started = True
            return True

        logger.error(f"Chromium 启动失败: {start_result.stdout}")
        return False

    async def _execute_cdp_script(self, action_code: str, timeout: int = 60) -> dict:
        """在沙箱中执行 CDP 连接的 Playwright 脚本

        脚本内部会自动启动 Chrome（如果未运行）并通过 CDP 连接。

        Args:
            action_code: 要执行的操作代码
            timeout: 超时时间（秒）

        Returns:
            dict: 执行结果 {"success": bool, "data": any, "error": str}
        """
        total_start = time.time()

        # 处理 action_code 的缩进
        indent = "                "  # 16 spaces (inside try block)
        lines = action_code.strip().split("\n")
        indented_lines = [lines[0]] + [indent + line if line.strip() else line for line in lines[1:]]
        indented_action_code = "\n".join(indented_lines)

        script = CDP_SCRIPT_TEMPLATE.format(action_code=indented_action_code)

        # 使用 heredoc 方式执行多行脚本
        command = f"python3 << 'PLAYWRIGHT_EOF'\n{script}\nPLAYWRIGHT_EOF"

        prep_time = time.time() - total_start
        exec_start = time.time()

        sandbox_service = await SandboxCompositionRoot.get_service()
        result = await sandbox_service.execute_in_session(
            conversation_id=self.conversation_id,
            command=command,
            timeout=timeout,
            allow_network=True,
        )

        exec_time = time.time() - exec_start
        logger.info(f"[性能] CDP脚本执行 | 准备: {prep_time:.2f}s, 沙箱执行: {exec_time:.2f}s")

        if not result.success:
            return {
                "success": False,
                "data": None,
                "error": result.error or result.stderr or "执行失败",
            }

        # 解析输出中的 JSON 结果
        try:
            stdout = result.stdout.strip() if result.stdout else ""
            if stdout:
                lines = stdout.split("\n")
                for line in reversed(lines):
                    line = line.strip()
                    if line.startswith("{") and line.endswith("}"):
                        total_time = time.time() - total_start
                        logger.info(f"[性能] CDP脚本总耗时: {total_time:.2f}s")
                        return json.loads(line)
            return {"success": False, "data": None, "error": "无法解析执行结果"}
        except json.JSONDecodeError as e:
            return {"success": False, "data": None, "error": f"JSON 解析错误: {e}"}

    async def execute(
            self,
            action: str,
            url: Optional[str] = None,
            selector: Optional[str] = None,
            text: Optional[str] = None,
            script: Optional[str] = None,
            full_page: bool = True,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            # search action parameters
            engine: str = "google",
            query: Optional[str] = None,
            max_results: int = 10,
            extract_results: bool = True,
            # fill_form action parameters
            fields: Optional[list] = None,
            submit_selector: Optional[str] = None,
            wait_after_submit: Optional[str] = None,
            # extract action parameters
            items: Optional[list] = None,
            # batch action parameters
            steps: Optional[list] = None,
            push_frame_strategy: str = "last",
            ctx: Optional[ToolExecutionContext] = None,
            **kwargs,
    ) -> ToolResult:
        """执行浏览器自动化操作"""
        self._current_task_id = ctx.task_id if ctx else None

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
            push_frame=push_frame,
            engine=engine,
            query=query,
            max_results=max_results,
            extract_results=extract_results,
            fields=fields,
            submit_selector=submit_selector,
            wait_after_submit=wait_after_submit,
            items=items,
            steps=steps,
            push_frame_strategy=push_frame_strategy,
        )

    def _is_visualization_enabled(self) -> bool:
        """检查是否启用浏览器可视化"""
        from src._infrastructure.config import get_settings
        settings = get_settings()
        return settings.browser_visualization_enabled and self._current_task_id is not None

    async def _capture_and_push_frame(self, url: str = "", title: str = "") -> None:
        """截图并推送浏览器帧事件"""
        if not self._is_visualization_enabled():
            return

        try:
            from src._infrastructure.event.domain import TaskEvent, EventType, BrowserFrameData
            from src._infrastructure.event.infrastructure import event_bus

            screenshot_path = "/home/workspace/browser_frame.png"

            action_code = f'''
await page.screenshot(path="{screenshot_path}", full_page=False)
result["data"] = {{"path": "{screenshot_path}", "url": page.url, "title": await page.title()}}
'''
            exec_result = await self._execute_cdp_script(action_code, timeout=30)

            if not exec_result["success"]:
                logger.warning(f"浏览器帧截图失败: {exec_result['error']}")
                return

            data = exec_result.get("data") or {}
            current_url = data.get("url", url)
            current_title = data.get("title", title)

            # 读取截图文件
            sandbox_service = await SandboxCompositionRoot.get_service()
            screenshot_bytes = await sandbox_service.read_file_from_session(
                conversation_id=self.conversation_id,
                path=screenshot_path,
            )

            # 上传到存储
            from src._infrastructure.storage import get_storage
            from src.resource.application.resource_service import resource_service

            storage = get_storage()
            storage_key = storage.generate_key(None, "browser_frame.png")
            storage.put_object(storage_key, screenshot_bytes, "image/png")

            resource = await resource_service.create_resource(
                storage_key=storage_key,
                filename="browser_frame.png",
                content_type="image/png",
                size=len(screenshot_bytes),
            )

            preview_url = resource_service.get_preview_url(resource)

            frame_data = BrowserFrameData(
                frame_id=str(uuid.uuid4()),
                url=current_url,
                title=current_title,
                image_url=preview_url,
                width=1280,
                height=720,
                timestamp=time.time(),
            )

            event = TaskEvent(
                task_id=self._current_task_id,
                conversation_id=self.conversation_id,
                event_type=EventType.CONTENT_BROWSER_FRAME,
                data=frame_data,
            )

            await event_bus.emit(event)
            logger.debug(f"浏览器帧事件已推送 | url: {current_url}")

        except Exception as e:
            logger.warning(f"推送浏览器帧失败: {e}")

    async def _handle_navigate(
            self, url: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理导航操作"""
        total_start = time.time()

        if not url:
            return ToolResult(output="错误: navigate 操作需要提供 url 参数")

        if is_internal_url(url):
            return ToolResult(output="错误: 不允许访问内网地址")

        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        # 优化：使用 networkidle 等待页面完全加载，并关闭可能的弹窗
        action_code = f'''
await page.goto("{url}", wait_until="networkidle", timeout={timeout * 1000})

# 等待页面稳定后，尝试关闭常见弹窗
try:
    # 关闭常见的弹窗/广告（百度、Google 等）
    close_selectors = [
        '[class*="close"]', '[class*="Close"]',
        '[aria-label="关闭"]', '[aria-label="close"]',
        '.modal-close', '.popup-close', '.dialog-close',
    ]
    for sel in close_selectors:
        try:
            btn = await page.query_selector(sel)
            if btn and await btn.is_visible():
                await btn.click(timeout=500)
                await page.wait_for_timeout(200)
        except:
            pass
except:
    pass

result["data"] = {{"url": page.url, "title": await page.title()}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 30)
        navigate_time = time.time() - total_start

        if exec_result["success"]:
            data = exec_result["data"] or {}

            # navigate 默认推送帧
            should_push_frame = push_frame if push_frame is not None else True
            frame_time = 0
            if should_push_frame:
                frame_start = time.time()
                await self._capture_and_push_frame(
                    url=data.get('url', url),
                    title=data.get('title', ''),
                )
                frame_time = time.time() - frame_start

            total_time = time.time() - total_start
            logger.info(f"[性能] 导航操作 | 导航: {navigate_time:.2f}s, 帧推送: {frame_time:.2f}s, 总计: {total_time:.2f}s")

            return ToolResult(
                output=f"导航成功\nURL: {data.get('url', url)}\n标题: {data.get('title', '未知')}"
            )
        else:
            return ToolResult(output=f"导航失败: {exec_result['error']}")

    async def _handle_screenshot(
            self,
            selector: Optional[str] = None,
            full_page: bool = True,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理截图操作"""
        total_start = time.time()
        screenshot_path = "/home/workspace/screenshot.png"

        if selector:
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
            full_page_str = "True" if full_page else "False"
            action_code = f'''
await page.screenshot(path="{screenshot_path}", full_page={full_page_str})
result["data"] = {{"path": "{screenshot_path}", "type": "page", "full_page": {full_page_str}}}
'''

        exec_result = await self._execute_cdp_script(action_code, timeout + 30)
        screenshot_time = time.time() - total_start

        if not exec_result["success"]:
            return ToolResult(output=f"截图失败: {exec_result['error']}")

        try:
            read_start = time.time()
            sandbox_service = await SandboxCompositionRoot.get_service()
            screenshot_bytes = await sandbox_service.read_file_from_session(
                conversation_id=self.conversation_id,
                path=screenshot_path,
            )
            read_time = time.time() - read_start

            upload_start = time.time()
            from src._infrastructure.storage import get_storage
            from src.resource.application.resource_service import resource_service

            storage = get_storage()
            storage_key = storage.generate_key(None, "screenshot.png")
            storage.put_object(storage_key, screenshot_bytes, "image/png")

            resource = await resource_service.create_resource(
                storage_key=storage_key,
                filename="screenshot.png",
                content_type="image/png",
                size=len(screenshot_bytes),
            )

            preview_url = resource_service.get_preview_url(resource)
            upload_time = time.time() - upload_start

            # screenshot 默认推送帧（用户主动请求看页面）
            should_push_frame = push_frame if push_frame is not None else True
            frame_time = 0
            if should_push_frame:
                frame_start = time.time()
                await self._capture_and_push_frame()
                frame_time = time.time() - frame_start

            total_time = time.time() - total_start
            logger.info(
                f"[性能] 截图操作 | 截图: {screenshot_time:.2f}s, 读取: {read_time:.2f}s, 上传: {upload_time:.2f}s, 帧推送: {frame_time:.2f}s, 总计: {total_time:.2f}s")

            return ToolResult(
                output=f"截图成功\n预览链接: {preview_url}",
                ref_id=resource.file_id,
                skip_compression=True,
            )

        except Exception as e:
            logger.error(f"截图上传失败: {e}")
            return ToolResult(output=f"截图上传失败: {str(e)}")

    async def _handle_click(
            self, selector: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理点击操作"""
        if not selector:
            return ToolResult(output="错误: click 操作需要提供 selector 参数")

        escaped_selector = selector.replace('"', '\\"')
        # 优化：使用 JS 滚动和强制点击，避免 Playwright 的可见性检查超时
        action_code = f'''
# 先等待元素出现在 DOM 中（短超时）
element = await page.wait_for_selector("{escaped_selector}", state="attached", timeout={min(timeout, 5) * 1000})
if not element:
    result["success"] = False
    result["error"] = "元素未找到: {escaped_selector}"
else:
    # 使用 JS 滚动元素到视口（不会超时）
    await page.evaluate("""(selector) => {{
        const el = document.querySelector(selector);
        if (el) {{
            el.scrollIntoView({{behavior: 'instant', block: 'center'}});
            // 强制显示
            el.style.display = 'block';
            el.style.visibility = 'visible';
            el.style.opacity = '1';
        }}
    }}""", "{escaped_selector}")
    await page.wait_for_timeout(100)

    # 使用 force=True 强制点击（跳过可见性检查）
    await element.click(force=True, timeout={min(timeout, 3) * 1000})
    result["data"] = {{"selector": "{escaped_selector}", "clicked": True}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 10)

        if exec_result["success"]:
            # click 默认推送帧
            should_push_frame = push_frame if push_frame is not None else True
            if should_push_frame:
                await self._capture_and_push_frame()
            return ToolResult(output=f"点击成功: {selector}")
        else:
            return ToolResult(output=f"点击失败: {exec_result['error']}")

    async def _handle_type(
            self,
            selector: Optional[str] = None,
            text: Optional[str] = None,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理输入操作"""
        if not selector:
            return ToolResult(output="错误: type 操作需要提供 selector 参数")
        if not text:
            return ToolResult(output="错误: type 操作需要提供 text 参数")

        escaped_text = text.replace("\\", "\\\\").replace('"', '\\"')
        escaped_selector = selector.replace('"', '\\"')

        # 优化：使用 JS 滚动和强制填充，避免 Playwright 的可见性检查超时
        action_code = f'''
# 先等待元素出现在 DOM 中（短超时）
element = await page.wait_for_selector("{escaped_selector}", state="attached", timeout={min(timeout, 5) * 1000})
if not element:
    result["success"] = False
    result["error"] = "元素未找到: {escaped_selector}"
else:
    # 使用 JS 滚动元素到视口并聚焦（不会超时）
    await page.evaluate("""(selector) => {{
        const el = document.querySelector(selector);
        if (el) {{
            el.scrollIntoView({{behavior: 'instant', block: 'center'}});
            // 强制显示
            el.style.display = 'block';
            el.style.visibility = 'visible';
            el.style.opacity = '1';
            el.focus();
        }}
    }}""", "{escaped_selector}")
    await page.wait_for_timeout(100)

    # 使用 force=True 强制填充（跳过可见性检查）
    await element.fill("{escaped_text}", force=True, timeout={min(timeout, 3) * 1000})
    result["data"] = {{"selector": "{escaped_selector}", "text": "{escaped_text}"}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 10)

        if exec_result["success"]:
            # type 默认不推送帧（输入不改变页面布局）
            should_push_frame = push_frame if push_frame is not None else False
            if should_push_frame:
                await self._capture_and_push_frame()
            return ToolResult(output=f"输入成功: 在 {selector} 中输入了文本")
        else:
            return ToolResult(output=f"输入失败: {exec_result['error']}")

    async def _handle_wait(
            self, selector: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理等待操作"""
        if not selector:
            return ToolResult(output="错误: wait 操作需要提供 selector 参数")

        action_code = f'''
element = await page.wait_for_selector("{selector}", timeout={timeout * 1000})
result["data"] = {{"selector": "{selector}", "found": element is not None}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 30)

        if exec_result["success"]:
            # wait 默认不推送帧（等待不改变页面）
            should_push_frame = push_frame if push_frame is not None else False
            if should_push_frame:
                await self._capture_and_push_frame()
            return ToolResult(output=f"等待成功: 元素 {selector} 已出现")
        else:
            return ToolResult(output=f"等待失败: {exec_result['error']}")

    async def _handle_get_text(
            self, selector: Optional[str] = None, timeout: int = 10, **kwargs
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
        exec_result = await self._execute_cdp_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            text = data.get("text", "")
            return ToolResult(output=f"获取文本成功:\n{text}")
        else:
            return ToolResult(output=f"获取文本失败: {exec_result['error']}")

    async def _handle_get_html(
            self, selector: Optional[str] = None, timeout: int = 10, **kwargs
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
        exec_result = await self._execute_cdp_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            html = data.get("html", "")
            if len(html) > 10000:
                html = html[:10000] + "\n... (内容已截断)"
            return ToolResult(output=f"获取 HTML 成功:\n{html}")
        else:
            return ToolResult(output=f"获取 HTML 失败: {exec_result['error']}")

    async def _handle_evaluate(
            self, script: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理执行 JavaScript 操作"""
        if not script:
            return ToolResult(output="错误: evaluate 操作需要提供 script 参数")

        escaped_script = script.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

        action_code = f'''
js_result = await page.evaluate("{escaped_script}")
result["data"] = {{"result": js_result}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            js_result = data.get("result")
            if js_result is not None:
                result_str = json.dumps(js_result, ensure_ascii=False, indent=2)
            else:
                result_str = "undefined"
            # evaluate 默认不推送帧（取决于 JS 是否改变页面，由调用者决定）
            should_push_frame = push_frame if push_frame is not None else False
            if should_push_frame:
                await self._capture_and_push_frame()
            return ToolResult(output=f"JavaScript 执行成功:\n{result_str}")
        else:
            return ToolResult(output=f"JavaScript 执行失败: {exec_result['error']}")

    # ==================== 复合操作 ====================

    # 搜索引擎配置
    SEARCH_ENGINES = {
        "google": {
            "url": "https://www.google.com",
            "input_selector": 'textarea[name="q"], input[name="q"]',
            "submit_selector": 'input[name="btnK"], button[type="submit"]',
            "result_selector": "#search .g",
            "title_selector": "h3",
            "link_selector": "a",
            "snippet_selector": '[data-sncf], [data-content-feature="1"], .VwiC3b',
        },
        "baidu": {
            "url": "https://www.baidu.com",
            "input_selector": "#kw",
            "submit_selector": "#su",
            "result_selector": "#content_left .result, #content_left .c-container",
            "title_selector": "h3 a, .c-title a",
            "link_selector": "h3 a, .c-title a",
            "snippet_selector": ".c-abstract, .content-right_8Zs40",
        },
        "bing": {
            "url": "https://www.bing.com",
            "input_selector": "#sb_form_q",
            "submit_selector": "#sb_form button[type='submit'], #search_icon",
            "result_selector": "#b_results .b_algo",
            "title_selector": "h2 a",
            "link_selector": "h2 a",
            "snippet_selector": ".b_caption p, .b_algoSlug",
        },
    }

    async def _handle_search(
            self,
            engine: str = "google",
            query: Optional[str] = None,
            max_results: int = 10,
            extract_results: bool = True,
            timeout: int = 30,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理搜索操作 - 复合操作，一次完成搜索和结果提取"""
        if not query:
            return ToolResult(output="错误: search 操作需要提供 query 参数")

        engine = engine.lower()
        if engine not in self.SEARCH_ENGINES:
            return ToolResult(output=f"错误: 不支持的搜索引擎 '{engine}'，支持: google, baidu, bing")

        config = self.SEARCH_ENGINES[engine]
        escaped_query = query.replace("\\", "\\\\").replace('"', '\\"').replace("'", "\\'")

        # 构建复合操作脚本
        action_code = f'''
# 1. 导航到搜索引擎
await page.goto("{config['url']}", wait_until="networkidle", timeout={timeout * 1000})

# 2. 等待搜索框并输入
input_el = await page.wait_for_selector("{config['input_selector']}", timeout=10000)
if not input_el:
    result["success"] = False
    result["error"] = "搜索框未找到"
else:
    await input_el.fill("{escaped_query}", force=True)
    await page.wait_for_timeout(300)

    # 3. 提交搜索（尝试按回车或点击按钮）
    try:
        await input_el.press("Enter")
    except:
        try:
            submit_btn = await page.query_selector("{config['submit_selector']}")
            if submit_btn:
                await submit_btn.click(force=True)
        except:
            pass

    # 4. 等待搜索结果加载
    await page.wait_for_load_state("networkidle", timeout={timeout * 1000})
    await page.wait_for_timeout(1000)

    # 5. 提取搜索结果
    search_results = []
    if {str(extract_results).lower()}:
        try:
            result_elements = await page.query_selector_all("{config['result_selector']}")
            for i, el in enumerate(result_elements[:{max_results}]):
                try:
                    title_el = await el.query_selector("{config['title_selector']}")
                    link_el = await el.query_selector("{config['link_selector']}")
                    snippet_el = await el.query_selector("{config['snippet_selector']}")

                    title = await title_el.text_content() if title_el else ""
                    link = await link_el.get_attribute("href") if link_el else ""
                    snippet = await snippet_el.text_content() if snippet_el else ""

                    if title and link:
                        search_results.append({{
                            "index": i + 1,
                            "title": title.strip(),
                            "url": link,
                            "snippet": snippet.strip() if snippet else ""
                        }})
                except Exception as e:
                    pass
        except Exception as e:
            pass

    result["data"] = {{
        "engine": "{engine}",
        "query": "{escaped_query}",
        "url": page.url,
        "title": await page.title(),
        "results": search_results,
        "results_count": len(search_results)
    }}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 60)

        if exec_result["success"]:
            data = exec_result["data"] or {}

            # search 默认推送帧（显示搜索结果页）
            should_push_frame = push_frame if push_frame is not None else True
            if should_push_frame:
                await self._capture_and_push_frame(
                    url=data.get('url', ''),
                    title=data.get('title', ''),
                )

            # 格式化输出
            results = data.get("results", [])
            output_lines = [
                f"搜索成功 ({engine})",
                f"查询: {query}",
                f"URL: {data.get('url', '')}",
                f"找到 {len(results)} 条结果:",
                "",
            ]

            for r in results:
                output_lines.append(f"{r['index']}. {r['title']}")
                output_lines.append(f"   链接: {r['url']}")
                if r.get('snippet'):
                    snippet = r['snippet'][:200] + "..." if len(r['snippet']) > 200 else r['snippet']
                    output_lines.append(f"   摘要: {snippet}")
                output_lines.append("")

            return ToolResult(output="\n".join(output_lines))
        else:
            return ToolResult(output=f"搜索失败: {exec_result['error']}")

    async def _handle_fill_form(
            self,
            fields: Optional[list] = None,
            submit_selector: Optional[str] = None,
            wait_after_submit: Optional[str] = None,
            timeout: int = 30,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理表单填写操作 - 复合操作，批量填写多个字段并可选提交"""
        if not fields or not isinstance(fields, list) or len(fields) == 0:
            return ToolResult(output="错误: fill_form 操作需要提供 fields 参数（字段列表）")

        # 验证字段格式
        for i, field in enumerate(fields):
            if not isinstance(field, dict) or "selector" not in field or "value" not in field:
                return ToolResult(output=f"错误: fields[{i}] 格式错误，需要包含 selector 和 value")

        # 构建字段填写代码
        fields_json = json.dumps(fields, ensure_ascii=False)
        escaped_submit = submit_selector.replace('"', '\\"') if submit_selector else ""
        escaped_wait = wait_after_submit.replace('"', '\\"') if wait_after_submit else ""

        action_code = f'''
fields = {fields_json}
filled_fields = []
errors = []

# 批量填写字段
for field in fields:
    selector = field["selector"]
    value = field["value"]
    try:
        element = await page.wait_for_selector(selector, state="attached", timeout=5000)
        if element:
            # 滚动到元素并聚焦
            await page.evaluate("""(selector) => {{
                const el = document.querySelector(selector);
                if (el) {{
                    el.scrollIntoView({{behavior: 'instant', block: 'center'}});
                    el.style.display = 'block';
                    el.style.visibility = 'visible';
                    el.style.opacity = '1';
                    el.focus();
                }}
            }}""", selector)
            await page.wait_for_timeout(50)

            # 填充值
            await element.fill(value, force=True, timeout=3000)
            filled_fields.append({{"selector": selector, "success": True}})
        else:
            errors.append(f"元素未找到: {{selector}}")
            filled_fields.append({{"selector": selector, "success": False, "error": "元素未找到"}})
    except Exception as e:
        errors.append(f"填写 {{selector}} 失败: {{str(e)}}")
        filled_fields.append({{"selector": selector, "success": False, "error": str(e)}})

# 可选：提交表单
submitted = False
submit_error = None
if "{escaped_submit}":
    try:
        submit_btn = await page.wait_for_selector("{escaped_submit}", state="attached", timeout=5000)
        if submit_btn:
            await page.evaluate("""(selector) => {{
                const el = document.querySelector(selector);
                if (el) {{
                    el.scrollIntoView({{behavior: 'instant', block: 'center'}});
                }}
            }}""", "{escaped_submit}")
            await submit_btn.click(force=True, timeout=3000)
            submitted = True

            # 等待页面加载
            await page.wait_for_load_state("networkidle", timeout={timeout * 1000})
    except Exception as e:
        submit_error = str(e)

# 可选：等待特定元素
waited = False
wait_error = None
if "{escaped_wait}" and submitted:
    try:
        await page.wait_for_selector("{escaped_wait}", timeout={timeout * 1000})
        waited = True
    except Exception as e:
        wait_error = str(e)

result["data"] = {{
    "filled_fields": filled_fields,
    "filled_count": len([f for f in filled_fields if f["success"]]),
    "total_count": len(fields),
    "submitted": submitted,
    "submit_error": submit_error,
    "waited": waited,
    "wait_error": wait_error,
    "url": page.url,
    "title": await page.title(),
    "errors": errors
}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 60)

        if exec_result["success"]:
            data = exec_result["data"] or {}

            # fill_form 只在提交后推送帧
            should_push_frame = push_frame if push_frame is not None else data.get("submitted", False)
            if should_push_frame:
                await self._capture_and_push_frame(
                    url=data.get('url', ''),
                    title=data.get('title', ''),
                )

            # 格式化输出
            output_lines = [
                f"表单填写完成",
                f"成功填写: {data.get('filled_count', 0)}/{data.get('total_count', 0)} 个字段",
            ]

            if data.get("submitted"):
                output_lines.append("表单已提交")
            if data.get("submit_error"):
                output_lines.append(f"提交错误: {data['submit_error']}")
            if data.get("waited"):
                output_lines.append(f"等待元素已出现: {wait_after_submit}")
            if data.get("wait_error"):
                output_lines.append(f"等待错误: {data['wait_error']}")

            errors = data.get("errors", [])
            if errors:
                output_lines.append("\n错误:")
                for err in errors:
                    output_lines.append(f"  - {err}")

            return ToolResult(output="\n".join(output_lines))
        else:
            return ToolResult(output=f"表单填写失败: {exec_result['error']}")

    async def _handle_extract(
            self,
            items: Optional[list] = None,
            timeout: int = 30,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理数据提取操作 - 复合操作，批量提取多个数据项"""
        if not items or not isinstance(items, list) or len(items) == 0:
            return ToolResult(output="错误: extract 操作需要提供 items 参数（提取项列表）")

        # 验证项目格式
        for i, item in enumerate(items):
            if not isinstance(item, dict) or "name" not in item or "selector" not in item:
                return ToolResult(output=f"错误: items[{i}] 格式错误，需要包含 name 和 selector")

        items_json = json.dumps(items, ensure_ascii=False)

        action_code = f'''
items = {items_json}
extracted_data = {{}}
errors = []

for item in items:
    name = item["name"]
    selector = item["selector"]
    item_type = item.get("type", "text")
    attr = item.get("attr", "")

    try:
        if item_type == "list":
            # 提取多个元素
            elements = await page.query_selector_all(selector)
            values = []
            for el in elements:
                if attr:
                    val = await el.get_attribute(attr)
                else:
                    val = await el.text_content()
                if val:
                    values.append(val.strip())
            extracted_data[name] = values
        else:
            # 提取单个元素
            element = await page.query_selector(selector)
            if element:
                if item_type == "html":
                    val = await element.inner_html()
                elif item_type == "attribute" and attr:
                    val = await element.get_attribute(attr)
                else:  # text
                    val = await element.text_content()
                extracted_data[name] = val.strip() if val else None
            else:
                extracted_data[name] = None
                errors.append(f"元素未找到: {{name}} ({{selector}})")
    except Exception as e:
        extracted_data[name] = None
        errors.append(f"提取 {{name}} 失败: {{str(e)}}")

result["data"] = {{
    "extracted": extracted_data,
    "extracted_count": len([v for v in extracted_data.values() if v is not None]),
    "total_count": len(items),
    "url": page.url,
    "title": await page.title(),
    "errors": errors
}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}

            # extract 默认不推送帧（只读操作）
            should_push_frame = push_frame if push_frame is not None else False
            if should_push_frame:
                await self._capture_and_push_frame(
                    url=data.get('url', ''),
                    title=data.get('title', ''),
                )

            # 格式化输出
            extracted = data.get("extracted", {})
            output_lines = [
                f"数据提取完成",
                f"成功提取: {data.get('extracted_count', 0)}/{data.get('total_count', 0)} 项",
                "",
                "提取结果:",
            ]

            for name, value in extracted.items():
                if isinstance(value, list):
                    output_lines.append(f"  {name}: [{len(value)} 项]")
                    for i, v in enumerate(value[:5]):  # 最多显示 5 项
                        v_str = str(v)[:100] + "..." if len(str(v)) > 100 else str(v)
                        output_lines.append(f"    [{i + 1}] {v_str}")
                    if len(value) > 5:
                        output_lines.append(f"    ... 还有 {len(value) - 5} 项")
                elif value is not None:
                    v_str = str(value)[:200] + "..." if len(str(value)) > 200 else str(value)
                    output_lines.append(f"  {name}: {v_str}")
                else:
                    output_lines.append(f"  {name}: (未找到)")

            errors = data.get("errors", [])
            if errors:
                output_lines.append("\n错误:")
                for err in errors:
                    output_lines.append(f"  - {err}")

            return ToolResult(output="\n".join(output_lines))
        else:
            return ToolResult(output=f"数据提取失败: {exec_result['error']}")

    async def _handle_batch(
            self,
            steps: Optional[list] = None,
            push_frame_strategy: str = "last",
            timeout: int = 60,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理批量操作 - 复合操作，一次执行多个步骤"""
        if not steps or not isinstance(steps, list) or len(steps) == 0:
            return ToolResult(output="错误: batch 操作需要提供 steps 参数（步骤列表）")

        # 验证步骤格式
        valid_actions = ["navigate", "click", "type", "wait", "evaluate", "get_text", "get_html"]
        for i, step in enumerate(steps):
            if not isinstance(step, dict) or "action" not in step:
                return ToolResult(output=f"错误: steps[{i}] 格式错误，需要包含 action")
            if step["action"] not in valid_actions:
                return ToolResult(output=f"错误: steps[{i}] 的 action '{step['action']}' 不支持，支持: {', '.join(valid_actions)}")

        steps_json = json.dumps(steps, ensure_ascii=False)

        action_code = f'''
steps = {steps_json}
step_results = []
current_step = 0
total_steps = len(steps)

for i, step in enumerate(steps):
    current_step = i + 1
    action = step["action"]
    step_result = {{"step": current_step, "action": action, "success": False, "error": None, "data": None}}

    try:
        if action == "navigate":
            url = step.get("url", "")
            if not url:
                step_result["error"] = "navigate 需要 url 参数"
            else:
                await page.goto(url, wait_until="networkidle", timeout=30000)
                step_result["success"] = True
                step_result["data"] = {{"url": page.url, "title": await page.title()}}

        elif action == "click":
            selector = step.get("selector", "")
            if not selector:
                step_result["error"] = "click 需要 selector 参数"
            else:
                element = await page.wait_for_selector(selector, state="attached", timeout=5000)
                if element:
                    await page.evaluate(\"\"\"(selector) => {{
                        const el = document.querySelector(selector);
                        if (el) {{
                            el.scrollIntoView({{behavior: 'instant', block: 'center'}});
                        }}
                    }}\"\"\", selector)
                    await element.click(force=True, timeout=3000)
                    step_result["success"] = True
                    step_result["data"] = {{"selector": selector}}
                else:
                    step_result["error"] = f"元素未找到: {{selector}}"

        elif action == "type":
            selector = step.get("selector", "")
            text = step.get("text", "")
            if not selector or not text:
                step_result["error"] = "type 需要 selector 和 text 参数"
            else:
                element = await page.wait_for_selector(selector, state="attached", timeout=5000)
                if element:
                    await page.evaluate(\"\"\"(selector) => {{
                        const el = document.querySelector(selector);
                        if (el) {{
                            el.scrollIntoView({{behavior: 'instant', block: 'center'}});
                            el.focus();
                        }}
                    }}\"\"\", selector)
                    await element.fill(text, force=True, timeout=3000)
                    step_result["success"] = True
                    step_result["data"] = {{"selector": selector, "text": text}}
                else:
                    step_result["error"] = f"元素未找到: {{selector}}"

        elif action == "wait":
            selector = step.get("selector", "")
            if not selector:
                step_result["error"] = "wait 需要 selector 参数"
            else:
                element = await page.wait_for_selector(selector, timeout=10000)
                step_result["success"] = element is not None
                step_result["data"] = {{"selector": selector, "found": element is not None}}
                if not element:
                    step_result["error"] = f"等待超时: {{selector}}"

        elif action == "evaluate":
            script = step.get("script", "")
            if not script:
                step_result["error"] = "evaluate 需要 script 参数"
            else:
                js_result = await page.evaluate(script)
                step_result["success"] = True
                step_result["data"] = {{"result": js_result}}

        elif action == "get_text":
            selector = step.get("selector", "")
            if not selector:
                step_result["error"] = "get_text 需要 selector 参数"
            else:
                element = await page.wait_for_selector(selector, timeout=5000)
                if element:
                    text = await element.text_content()
                    step_result["success"] = True
                    step_result["data"] = {{"selector": selector, "text": text}}
                else:
                    step_result["error"] = f"元素未找到: {{selector}}"

        elif action == "get_html":
            selector = step.get("selector", "")
            if not selector:
                step_result["error"] = "get_html 需要 selector 参数"
            else:
                element = await page.wait_for_selector(selector, timeout=5000)
                if element:
                    html = await element.inner_html()
                    step_result["success"] = True
                    step_result["data"] = {{"selector": selector, "html": html[:5000] if len(html) > 5000 else html}}
                else:
                    step_result["error"] = f"元素未找到: {{selector}}"

    except Exception as e:
        step_result["error"] = str(e)

    step_results.append(step_result)

    # 如果步骤失败，停止执行
    if not step_result["success"]:
        break

result["data"] = {{
    "steps": step_results,
    "completed_steps": len([s for s in step_results if s["success"]]),
    "total_steps": total_steps,
    "all_success": all(s["success"] for s in step_results),
    "url": page.url,
    "title": await page.title()
}}
'''
        exec_result = await self._execute_cdp_script(action_code, timeout + 60)

        if exec_result["success"]:
            data = exec_result["data"] or {}

            # 根据 push_frame_strategy 决定是否推送帧
            if push_frame is not None:
                should_push_frame = push_frame
            elif push_frame_strategy == "last":
                should_push_frame = True
            elif push_frame_strategy == "none":
                should_push_frame = False
            else:  # "all" - 但这里只能推送最后一帧
                should_push_frame = True

            if should_push_frame:
                await self._capture_and_push_frame(
                    url=data.get('url', ''),
                    title=data.get('title', ''),
                )

            # 格式化输出
            step_results = data.get("steps", [])
            output_lines = [
                f"批量操作完成",
                f"成功步骤: {data.get('completed_steps', 0)}/{data.get('total_steps', 0)}",
                f"全部成功: {'是' if data.get('all_success') else '否'}",
                "",
                "步骤详情:",
            ]

            for sr in step_results:
                status = "✓" if sr["success"] else "✗"
                output_lines.append(f"  {sr['step']}. [{status}] {sr['action']}")
                if sr.get("error"):
                    output_lines.append(f"      错误: {sr['error']}")
                if sr.get("data"):
                    # 简化显示数据
                    data_str = str(sr["data"])
                    if len(data_str) > 100:
                        data_str = data_str[:100] + "..."
                    output_lines.append(f"      数据: {data_str}")

            return ToolResult(output="\n".join(output_lines))
        else:
            return ToolResult(output=f"批量操作失败: {exec_result['error']}")


__all__ = ["BrowserUseTool"]
