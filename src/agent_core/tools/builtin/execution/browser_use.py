"""浏览器自动化工具

允许 Agent 在沙箱环境中使用 Playwright 进行网页自动化操作。
优化：使用持久化浏览器 + CDP 连接，避免每次操作都重启浏览器。
"""

import asyncio
import ipaddress
import json
import re
import time
import uuid
from typing import Any, Dict, Optional, Tuple

from urllib.parse import urlparse

from src._shared.utils.logger import get_logger
from src.sandbox.infrastructure.composition_root import SandboxCompositionRoot
from ...context import ToolResult
from ...core.tool import Tool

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
        host = (parsed.hostname or "").strip().lower()
        if not host:
            return True
        if host.endswith(".local"):
            return True
        for pattern in BLOCKED_HOST_PATTERNS:
            if re.match(pattern, host, re.IGNORECASE):
                return True
        try:
            ip = ipaddress.ip_address(host)
            return (
                    ip.is_private
                    or ip.is_loopback
                    or ip.is_link_local
                    or ip.is_reserved
                    or ip.is_multicast
                    or ip.is_unspecified
            )
        except ValueError:
            return False
    except Exception:
        return True


def normalize_url(raw_url: str) -> Tuple[Optional[str], Optional[str]]:
    """规范化 URL 并做基础校验"""
    if not raw_url:
        return None, "URL 为空"
    url = raw_url.strip()
    if "://" not in url:
        url = f"https://{url}"
    try:
        parsed = urlparse(url)
    except Exception:
        return None, "URL 解析失败"
    if parsed.scheme not in ("http", "https"):
        return None, "不支持的 URL 协议"
    return url, None


def js_literal(value: Any) -> str:
    """生成安全的 Python 字符串字面量（用于注入到 action_code）"""
    return repr(value)


# CDP 连接的 Playwright 脚本模板（包含启动 Chrome 的逻辑）
CDP_SCRIPT_TEMPLATE = '''
import asyncio
import json
import subprocess
import time
import os
import glob
import sys
import ipaddress
import urllib.parse

CDP_URL = "http://127.0.0.1:9222"
_perf = {{"start": time.time()}}

# 确保临时目录存在
os.makedirs("/tmp/browser_screenshots", exist_ok=True)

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

def is_internal_request(url: str) -> bool:
    """阻断内网/非 http(s) 请求"""
    try:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return True
        host = (parsed.hostname or "").strip().lower()
        if not host:
            return True
        if host.endswith(".local") or host in ("localhost", "localhost."):
            return True
        try:
            ip = ipaddress.ip_address(host)
            return (
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_reserved
                or ip.is_multicast
                or ip.is_unspecified
            )
        except ValueError:
            return False
    except Exception:
        return True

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

                # 统一拦截内网与非 http(s) 请求
                async def _route_handler(route, request):
                    try:
                        if is_internal_request(request.url):
                            await route.abort()
                        else:
                            await route.continue_()
                    except Exception:
                        try:
                            await route.abort()
                        except Exception:
                            pass

                try:
                    await context.route("**/*", _route_handler)
                except Exception:
                    pass
                _log_perf("route_ready")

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
- fill_form: Fill multiple fields in a form
- select_dropdown: Select an option from a dropdown
- search_and_click: Search by text and click the best match

Use cases:
- Web scraping and data extraction
- Automated form filling
- Taking screenshots of web pages
- Testing web interactions

Composite actions (fill_form, select_dropdown, search_and_click) reduce tool calls and improve performance.

Limitations:
- Cannot access internal/private network addresses
- Default timeout is 10 seconds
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
                    "fill_form",
                    "select_dropdown",
                    "search_and_click",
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
            "fields": {
                "type": "object",
                "description": "Fields mapping for fill_form action",
                "additionalProperties": {"type": "string"},
            },
            "value": {
                "type": "string",
                "description": "Value for select_dropdown action",
            },
            "label": {
                "type": "string",
                "description": "Label for select_dropdown action",
            },
            "query": {
                "type": "string",
                "description": "Query text for search_and_click action",
            },
            "element_type": {
                "type": "string",
                "description": "Selector scope for search_and_click action",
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
        },
        "required": ["action"],
    }

    async def _execute_cdp_script(self, conversation_id: str, action_code: str, timeout: int = 60) -> dict:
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
            conversation_id=conversation_id,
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
            fields: Optional[Dict[str, str]] = None,
            value: Optional[str] = None,
            label: Optional[str] = None,
            query: Optional[str] = None,
            element_type: Optional[str] = None,
            full_page: bool = True,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            _task_id: Optional[str] = None,
            _conversation_id: Optional[str] = None,
            **kwargs,
    ) -> ToolResult:
        """执行浏览器自动化操作"""
        handler = getattr(self, f"_handle_{action}", None)
        if not handler:
            return ToolResult(output=f"未知操作: {action}")

        return await handler(
            conversation_id=_conversation_id or "",
            url=url,
            selector=selector,
            text=text,
            script=script,
            fields=fields,
            value=value,
            label=label,
            query=query,
            element_type=element_type,
            full_page=full_page,
            timeout=timeout,
            push_frame=push_frame,
        )

    def _make_sandbox_path(self, prefix: str, ext: str = "jpg") -> str:
        """生成沙箱中的临时文件路径

        使用 /tmp 目录存储截图等临时文件，避免污染用户工作区。
        系统会自动清理 /tmp 目录，无需手动删除。
        """
        return f"/tmp/browser_screenshots/{prefix}_{uuid.uuid4().hex}.{ext}"

    def _is_retryable_error(self, error: str) -> bool:
        if not error:
            return False
        error_lc = error.lower()
        retry_keywords = [
            "timeout",
            "timed out",
            "element is not attached",
            "element not attached",
            "no node found",
            "execution context was destroyed",
            "target closed",
        ]
        return any(keyword in error_lc for keyword in retry_keywords)

    async def _execute_with_retry(
            self,
            conversation_id: str,
            action_name: str,
            action_code: str,
            timeout: int,
            max_retries: int = 2,
    ) -> Tuple[dict, int]:
        attempts = 0
        last_result: dict = {"success": False, "data": None, "error": "未执行"}
        for attempt in range(max_retries + 1):
            attempts = attempt + 1
            exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout)
            last_result = exec_result
            if exec_result.get("success"):
                return exec_result, attempts
            if not self._is_retryable_error(exec_result.get("error", "")):
                return exec_result, attempts
            wait_time = 0.5 * (2 ** attempt)
            logger.info(f"[{action_name}] 重试 {attempts}/{max_retries + 1}，等待 {wait_time:.1f}s")
            await asyncio.sleep(wait_time)
        return last_result, attempts

    def _build_frame_data(
            self,
            resource_id: str,
            url: str = "",
            title: str = "",
            width: int = 1280,
            height: int = 720,
    ):
        """构建浏览器帧数据（不发送事件，由 Agent 统一处理）"""
        from src._infrastructure.event.domain import BrowserFrameData

        return BrowserFrameData(
            frame_id=str(uuid.uuid4()),
            url=url,
            title=title,
            resource_id=resource_id,
            width=width,
            height=height,
            timestamp=time.time(),
        )

    # TODO: 性能优化 - 合并操作与截图
    # 当前流程：操作(1次沙箱调用) + 截图(1次沙箱调用) + 读取文件(1次沙箱调用) = 3次沙箱交互
    # 优化方案：
    # 1. 将截图逻辑嵌入到各 action 的 action_code 中，减少一次沙箱调用
    # 2. 当沙箱工作路径挂载 MinIO 时，可直接访问截图文件，省去 read_file_from_session 调用
    # 优化后：操作+截图(1次沙箱调用) + 直接访问MinIO = 1次沙箱交互
    async def _capture_frame(self, conversation_id: str, url: str = "", title: str = ""):
        """截图并返回浏览器帧数据（不发送事件，由 Agent 统一处理）

        Returns:
            BrowserFrameData 或 None（如果截图失败或未启用可视化）
        """
        try:
            screenshot_path = self._make_sandbox_path("browser_frame")

            # 获取 JPEG 质量配置
            quality = 85
            action_code = f'''
screenshot_path = {js_literal(screenshot_path)}
await page.screenshot(path=screenshot_path, full_page=False, type="jpeg", quality={quality})
result["data"] = {{
    "path": screenshot_path,
    "url": page.url,
    "title": await page.title(),
    "viewport": page.viewport_size
}}
'''
            exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout=30)

            if not exec_result["success"]:
                logger.warning(f"浏览器帧截图失败: {exec_result['error']}")
                return None

            data = exec_result.get("data") or {}
            current_url = data.get("url", url)
            current_title = data.get("title", title)
            viewport = data.get("viewport") or {}
            width = int(viewport.get("width") or 1280)
            height = int(viewport.get("height") or 720)

            # 读取截图文件
            sandbox_service = await SandboxCompositionRoot.get_service()
            screenshot_bytes = await sandbox_service.read_file_from_session(
                conversation_id=conversation_id,
                path=screenshot_path,
            )

            # 上传到存储
            from src._infrastructure.storage import get_storage
            from src.resource.application.resource_service import resource_service

            storage = get_storage()
            storage_key = storage.generate_key(None, "browser_frame.jpg")
            storage.put_object(storage_key, screenshot_bytes, "image/jpeg")

            resource = await resource_service.create_resource(
                storage_key=storage_key,
                filename="browser_frame.jpg",
                content_type="image/jpeg",
                size=len(screenshot_bytes),
            )

            logger.debug(f"浏览器帧已生成 | url: {current_url}")
            return self._build_frame_data(
                resource_id=resource.file_id,
                url=current_url,
                title=current_title,
                width=width,
                height=height,
            )

        except Exception as e:
            logger.warning(f"生成浏览器帧失败: {e}")
            return None

    async def _diagnose_click_failure(
            self, conversation_id: str, selector: str, timeout: int = 5
    ) -> Dict[str, Any]:
        """点击失败诊断"""
        diagnosis = {"root_cause": "未知", "suggestions": []}
        action_code = f'''
selector = {js_literal(selector)}
diagnosis = {{"root_cause": None, "suggestions": []}}

element = await page.query_selector(selector)
if not element:
    diagnosis["root_cause"] = "元素不存在"
    diagnosis["suggestions"] = [
        "检查 selector 是否正确",
        "尝试 search_and_click() 进行文本搜索",
        "元素可能在 iframe 内"
    ]
else:
    try:
        visible = await element.is_visible()
    except Exception:
        visible = False
    if not visible:
        diagnosis["root_cause"] = "元素不可见"
        diagnosis["suggestions"] = [
            "等待元素变为可见",
            "检查 CSS(display/visibility/opacity)",
            "重试 click(force=True)"
        ]
    else:
        try:
            enabled = await element.is_enabled()
        except Exception:
            enabled = True
        if not enabled:
            diagnosis["root_cause"] = "元素被禁用"
            diagnosis["suggestions"] = [
                "检查表单或页面状态",
                "等待交互条件满足后重试"
            ]

result["data"] = diagnosis
'''
        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 5)
        if exec_result.get("success"):
            return exec_result.get("data") or diagnosis
        return diagnosis

    async def _handle_navigate(
            self, conversation_id: str, url: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理导航操作"""
        total_start = time.time()

        if not url:
            return ToolResult(output="错误: navigate 操作需要提供 url 参数")

        normalized_url, error = normalize_url(url)
        if error:
            return ToolResult(output=f"错误: {error}")
        if is_internal_url(normalized_url):
            return ToolResult(output="错误: 不允许访问内网地址")
        url = normalized_url

        # 优化：使用 networkidle 等待页面完全加载，并关闭可能的弹窗
        action_code = f'''
url = {js_literal(url)}
await page.goto(url, wait_until="networkidle", timeout={timeout * 1000})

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
        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 30)
        navigate_time = time.time() - total_start

        if exec_result["success"]:
            data = exec_result["data"] or {}

            # navigate 默认推送帧
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            frame_time = 0
            if should_push_frame:
                frame_start = time.time()
                browser_frame = await self._capture_frame(
                    conversation_id=conversation_id,
                    url=data.get('url', url),
                    title=data.get('title', ''),
                )
                frame_time = time.time() - frame_start

            total_time = time.time() - total_start
            logger.info(f"[性能] 导航操作 | 导航: {navigate_time:.2f}s, 帧生成: {frame_time:.2f}s, 总计: {total_time:.2f}s")

            return ToolResult(
                output=f"导航成功\nURL: {data.get('url', url)}\n标题: {data.get('title', '未知')}",
                browser_frame=browser_frame,
            )
        else:
            return ToolResult(output=f"导航失败: {exec_result['error']}")

    async def _handle_screenshot(
            self,
            conversation_id: str,
            selector: Optional[str] = None,
            full_page: bool = True,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理截图操作"""
        total_start = time.time()
        screenshot_path = self._make_sandbox_path("screenshot")

        # 获取 JPEG 质量配置
        from src._infrastructure.config import get_settings
        settings = get_settings()
        quality = 85

        if selector:
            selector_literal = js_literal(selector)
            action_code = f'''
selector = {selector_literal}
element = await page.wait_for_selector(selector, timeout={timeout * 1000})
if element:
    await element.screenshot(path={js_literal(screenshot_path)}, type="jpeg", quality={quality})
    result["data"] = {{
        "path": {js_literal(screenshot_path)},
        "type": "element",
        "url": page.url,
        "title": await page.title(),
        "viewport": page.viewport_size
    }}
else:
    result["success"] = False
    result["error"] = "元素未找到: " + selector
'''
        else:
            full_page_str = "True" if full_page else "False"
            action_code = f'''
await page.screenshot(path={js_literal(screenshot_path)}, full_page={full_page_str}, type="jpeg", quality={quality})
result["data"] = {{
    "path": {js_literal(screenshot_path)},
    "type": "page",
    "full_page": {full_page_str},
    "url": page.url,
    "title": await page.title(),
    "viewport": page.viewport_size
}}
'''

        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 30)
        screenshot_time = time.time() - total_start

        if not exec_result["success"]:
            return ToolResult(output=f"截图失败: {exec_result['error']}")

        try:
            data = exec_result.get("data") or {}
            current_url = data.get("url", "")
            current_title = data.get("title", "")
            viewport = data.get("viewport") or {}
            width = int(viewport.get("width") or 1280)
            height = int(viewport.get("height") or 720)

            read_start = time.time()
            sandbox_service = await SandboxCompositionRoot.get_service()
            screenshot_bytes = await sandbox_service.read_file_from_session(
                conversation_id=conversation_id,
                path=screenshot_path,
            )
            read_time = time.time() - read_start

            upload_start = time.time()
            from src._infrastructure.storage import get_storage
            from src.resource.application.resource_service import resource_service

            storage = get_storage()
            storage_key = storage.generate_key(None, "screenshot.jpg")
            storage.put_object(storage_key, screenshot_bytes, "image/jpeg")

            resource = await resource_service.create_resource(
                storage_key=storage_key,
                filename="screenshot.jpg",
                content_type="image/jpeg",
                size=len(screenshot_bytes),
            )

            preview_url = resource_service.get_preview_url(resource)
            upload_time = time.time() - upload_start

            # screenshot 默认推送帧（用户主动请求看页面）
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            if should_push_frame:
                browser_frame = self._build_frame_data(
                    resource_id=resource.file_id,
                    url=current_url,
                    title=current_title,
                    width=width,
                    height=height,
                )

            total_time = time.time() - total_start
            logger.info(
                f"[性能] 截图操作 | 截图: {screenshot_time:.2f}s, 读取: {read_time:.2f}s, 上传: {upload_time:.2f}s, 总计: {total_time:.2f}s")

            return ToolResult(
                output=f"截图成功\n预览链接: {preview_url}",
                ref_id=resource.file_id,
                skip_compression=True,
                browser_frame=browser_frame,
            )

        except Exception as e:
            logger.error(f"截图上传失败: {e}")
            return ToolResult(output=f"截图上传失败: {str(e)}")

    async def _handle_click(
            self,
            conversation_id: str,
            selector: Optional[str] = None,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理点击操作"""
        if not selector:
            return ToolResult(output="错误: click 操作需要提供 selector 参数")

        selector_literal = js_literal(selector)
        # 优化：使用 JS 滚动和强制点击，避免 Playwright 的可见性检查超时
        action_code = f'''
# 先等待元素出现在 DOM 中（短超时）
selector = {selector_literal}
element = await page.wait_for_selector(selector, state="attached", timeout={min(timeout, 5) * 1000})
if not element:
    result["success"] = False
    result["error"] = "元素未找到: " + selector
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
    }}""", selector)
    await page.wait_for_timeout(100)

    # 使用 force=True 强制点击（跳过可见性检查）
    await element.click(force=True, timeout={min(timeout, 3) * 1000})
    result["data"] = {{"selector": selector, "clicked": True}}
'''
        exec_result, attempts = await self._execute_with_retry(
            conversation_id=conversation_id,
            action_name="click",
            action_code=action_code,
            timeout=timeout + 10,
            max_retries=2,
        )

        if exec_result["success"]:
            # click 默认推送帧
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=f"点击成功: {selector} (尝试 {attempts} 次)", browser_frame=browser_frame)
        else:
            diagnosis = await self._diagnose_click_failure(conversation_id, selector)
            suggestions = diagnosis.get("suggestions") or []
            suggestion_text = "\n建议:\n- " + "\n- ".join(suggestions) if suggestions else ""
            return ToolResult(output=f"点击失败: {exec_result['error']}{suggestion_text}")

    async def _handle_type(
            self,
            conversation_id: str,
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

        selector_literal = js_literal(selector)
        text_literal = js_literal(text)

        # 优化：使用 JS 滚动和强制填充，避免 Playwright 的可见性检查超时
        action_code = f'''
# 先等待元素出现在 DOM 中（短超时）
selector = {selector_literal}
text_value = {text_literal}
element = await page.wait_for_selector(selector, state="attached", timeout={min(timeout, 5) * 1000})
if not element:
    result["success"] = False
    result["error"] = "元素未找到: " + selector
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
    }}""", selector)
    await page.wait_for_timeout(100)

    # 使用 force=True 强制填充（跳过可见性检查）
    await element.fill(text_value, force=True, timeout={min(timeout, 3) * 1000})
    result["data"] = {{"selector": selector, "text": text_value}}
'''
        exec_result, attempts = await self._execute_with_retry(
            conversation_id=conversation_id,
            action_name="type",
            action_code=action_code,
            timeout=timeout + 10,
            max_retries=2,
        )

        if exec_result["success"]:
            # type 默认推送帧，让用户看到输入内容
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=f"输入成功: 在 {selector} 中输入了文本 (尝试 {attempts} 次)", browser_frame=browser_frame)
        else:
            return ToolResult(output=f"输入失败: {exec_result['error']}")

    async def _handle_wait(
            self, conversation_id: str, selector: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理等待操作"""
        if not selector:
            return ToolResult(output="错误: wait 操作需要提供 selector 参数")

        action_code = f'''
selector = {js_literal(selector)}
element = await page.wait_for_selector(selector, timeout={timeout * 1000})
result["data"] = {{"selector": selector, "found": element is not None}}
'''
        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 30)

        if exec_result["success"]:
            # wait 默认不推送帧（等待不改变页面）
            should_push_frame = push_frame if push_frame is not None else False
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=f"等待成功: 元素 {selector} 已出现", browser_frame=browser_frame)
        else:
            return ToolResult(output=f"等待失败: {exec_result['error']}")

    def _clean_whitespace(self, text: str) -> str:
        """清洗文本中的多余空白字符，保持内部结构不变"""
        if not text:
            return ""
        # 只去除整体首尾空白，保持内部结构（缩进、段落间距等）
        return text.strip()

    async def _handle_get_text(
            self,
            conversation_id: str,
            selector: Optional[str] = None,
            timeout: int = 10,
            **kwargs,
    ) -> ToolResult:
        """处理获取文本操作"""
        if not selector:
            return ToolResult(output="错误: get_text 操作需要提供 selector 参数")

        # 使用 state="attached" 而不是默认的 "visible"，因为获取文本不需要元素可见
        # 例如 sr-only 类的元素在视觉上不可见，但仍然可以获取其文本内容
        action_code = f'''
selector = {js_literal(selector)}
element = await page.wait_for_selector(selector, state="attached", timeout={timeout * 1000})
if element:
    text_content = await element.text_content()
    result["data"] = {{"selector": selector, "text": text_content}}
else:
    result["success"] = False
    result["error"] = "元素未找到: " + selector
'''
        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 10)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            text = self._clean_whitespace(data.get("text", ""))
            return ToolResult(output=text)
        else:
            logger.error(f"[get_text] 获取文本失败 | selector: {selector}, error: {exec_result['error']}")
            return ToolResult(output=f"获取文本失败: {exec_result['error']}")

    async def _handle_get_html(
            self,
            conversation_id: str,
            selector: Optional[str] = None,
            timeout: int = 10,
            **kwargs,
    ) -> ToolResult:
        """处理获取 HTML 操作"""
        if not selector:
            return ToolResult(output="错误: get_html 操作需要提供 selector 参数")

        # 使用 state="attached" 而不是默认的 "visible"，因为获取 HTML 不需要元素可见
        action_code = f'''
selector = {js_literal(selector)}
element = await page.wait_for_selector(selector, state="attached", timeout={timeout * 1000})
if element:
    html_content = await element.inner_html()
    result["data"] = {{"selector": selector, "html": html_content}}
else:
    result["success"] = False
    result["error"] = "元素未找到: " + selector
'''
        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 10)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            html = self._clean_whitespace(data.get("html", ""))
            if len(html) > 10000:
                html = html[:10000] + "\n... (内容已截断)"
            return ToolResult(output=html)
        else:
            logger.error(f"[get_html] 获取 HTML 失败 | selector: {selector}, error: {exec_result['error']}")
            return ToolResult(output=f"获取 HTML 失败: {exec_result['error']}")

    async def _handle_evaluate(
            self, conversation_id: str, script: Optional[str] = None, timeout: int = 10, push_frame: Optional[bool] = None, **kwargs
    ) -> ToolResult:
        """处理执行 JavaScript 操作"""
        if not script:
            return ToolResult(output="错误: evaluate 操作需要提供 script 参数")

        action_code = f'''
script = {js_literal(script)}
js_result = await page.evaluate(script)
result["data"] = {{"result": js_result}}
'''
        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 30)

        if exec_result["success"]:
            data = exec_result["data"] or {}
            js_result = data.get("result")
            if js_result is not None:
                result_str = json.dumps(js_result, ensure_ascii=False, indent=2)
            else:
                result_str = "undefined"
            # evaluate 默认不推送帧（取决于 JS 是否改变页面，由调用者决定）
            should_push_frame = push_frame if push_frame is not None else False
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=result_str, browser_frame=browser_frame)
        else:
            return ToolResult(output=f"JavaScript 执行失败: {exec_result['error']}")

    async def _handle_fill_form(
            self,
            conversation_id: str,
            fields: Optional[Dict[str, str]] = None,
            selector: Optional[str] = None,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理表单填充操作"""
        if not fields:
            return ToolResult(output="错误: fill_form 操作需要提供 fields 参数")

        action_code = f'''
form_selector = {js_literal(selector or "")}
fields = {js_literal(fields)}
results = {{"success": True, "filled": [], "failed": []}}

try:
    form = await page.query_selector(form_selector) if form_selector else await page.query_selector("body")
    if not form:
        results["success"] = False
        results["failed"].append({{"field": "__form__", "reason": "表单未找到"}})
    else:
        for field_name, field_value in fields.items():
            try:
                element = None
                for selector_pattern in [
                    "[name='" + field_name + "']",
                    "#" + field_name,
                    "[id='" + field_name + "']",
                    "[data-testid='" + field_name + "']",
                    "[aria-label='" + field_name + "']",
                ]:
                    element = await form.query_selector(selector_pattern)
                    if element:
                        break

                if not element:
                    results["failed"].append({{"field": field_name, "reason": "未找到"}})
                    continue

                await element.scroll_into_view_if_needed()
                await page.wait_for_timeout(80)

                tag_name = await element.evaluate("el => el.tagName.toLowerCase()")
                if tag_name == "select":
                    await element.select_option(value=str(field_value))
                elif tag_name == "textarea":
                    await element.fill(str(field_value), force=True)
                else:
                    input_type = (await element.get_attribute("type")) or ""
                    if input_type in ("checkbox", "radio"):
                        should_check = str(field_value).lower() in ("true", "yes", "1", "on")
                        is_checked = await element.is_checked()
                        if should_check != is_checked:
                            await element.click(force=True)
                    else:
                        await element.fill(str(field_value), force=True)

                results["filled"].append(field_name)
            except Exception as e:
                results["failed"].append({{"field": field_name, "reason": str(e)}})

    result["data"] = results
except Exception as e:
    result["success"] = False
    result["error"] = str(e)
'''

        exec_result = await self._execute_cdp_script(conversation_id, action_code, timeout + 10)

        if exec_result["success"]:
            data = exec_result.get("data", {})
            output = f"表单填充：{len(data.get('filled', []))} 成功"
            if data.get("failed"):
                output += f"，{len(data.get('failed'))} 失败"
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=output, browser_frame=browser_frame)
        return ToolResult(output=f"表单填充失败: {exec_result['error']}")

    async def _handle_select_dropdown(
            self,
            conversation_id: str,
            selector: Optional[str] = None,
            value: Optional[str] = None,
            label: Optional[str] = None,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理下拉框选择操作"""
        if not selector:
            return ToolResult(output="错误: select_dropdown 操作需要提供 selector 参数")
        if value is None and label is None:
            return ToolResult(output="错误: select_dropdown 操作需要提供 value 或 label 参数")

        action_code = f'''
import json

selector = {js_literal(selector)}
value = {js_literal(value)}
label = {js_literal(label)}

try:
    elem = await page.wait_for_selector(selector, timeout={timeout * 1000})
    await elem.scroll_into_view_if_needed()
    await page.wait_for_timeout(100)

    tag_name = await elem.evaluate("el => el.tagName.toLowerCase()")

    if tag_name == "select":
        if value is not None:
            await elem.select_option(value=str(value))
        else:
            await elem.select_option(label=str(label))
    else:
        # Custom dropdown
        await elem.click(force=True)
        await page.wait_for_timeout(300)

        option = None
        if value is not None:
            value_selector = f"[data-value={{json.dumps(str(value))}}]"
            option = await page.query_selector(value_selector)
            if not option:
                value_selector = f"[value={{json.dumps(str(value))}}]"
                option = await page.query_selector(value_selector)
        else:
            candidates = await page.query_selector_all("[role='option'], option, li, div, span, a")
            for cand in candidates:
                text = (await cand.text_content()) or ""
                if str(label).strip().lower() in text.strip().lower():
                    option = cand
                    break

        if option:
            await option.scroll_into_view_if_needed()
            await page.wait_for_timeout(100)
            await option.click(force=True)
        else:
            result["success"] = False
            result["error"] = "选项未找到"

    result["data"] = {{"selected": value if value is not None else label}}

except Exception as e:
    result["success"] = False
    result["error"] = str(e)
'''

        exec_result, attempts = await self._execute_with_retry(
            conversation_id=conversation_id,
            action_name="select_dropdown",
            action_code=action_code,
            timeout=timeout + 10,
            max_retries=1,
        )

        if exec_result["success"]:
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=f"选项选择成功 (尝试 {attempts} 次)", browser_frame=browser_frame)
        return ToolResult(output=f"选项选择失败: {exec_result['error']}")

    async def _handle_search_and_click(
            self,
            conversation_id: str,
            query: Optional[str] = None,
            element_type: Optional[str] = None,
            timeout: int = 10,
            push_frame: Optional[bool] = None,
            **kwargs,
    ) -> ToolResult:
        """处理文本搜索并点击操作"""
        if not query:
            return ToolResult(output="错误: search_and_click 操作需要提供 query 参数")

        action_code = f'''
query = {js_literal(query)}
element_type = {js_literal(element_type)}

try:
    selector = element_type or 'button, a, [role="button"], [onclick], input[type="button"], input[type="submit"]'

    candidates = []
    exact_candidates = []
    elements = await page.query_selector_all(selector)
    for elem in elements:
        text = (await elem.text_content()) or ""
        if not text:
            text = (await elem.get_attribute("value")) or ""
        text_norm = text.strip()
        if not text_norm:
            continue
        rect = await elem.bounding_box()
        if not rect or rect.get("width", 0) <= 0 or rect.get("height", 0) <= 0:
            continue

        if text_norm.lower() == str(query).strip().lower():
            exact_candidates.append((elem, text_norm[:60]))
        elif str(query).strip().lower() in text_norm.lower():
            candidates.append((elem, text_norm[:60]))

    target = None
    if exact_candidates:
        target = exact_candidates[0]
    elif candidates:
        target = candidates[0]

    if not target:
        result["success"] = False
        result["error"] = "未找到包含 '" + str(query) + "' 的元素"
    else:
        target_elem, text = target
        await target_elem.scroll_into_view_if_needed()
        await page.wait_for_timeout(100)
        await target_elem.click(force=True)
        result["data"] = {{"clicked": text}}

except Exception as e:
    result["success"] = False
    result["error"] = str(e)
'''

        exec_result, attempts = await self._execute_with_retry(
            conversation_id=conversation_id,
            action_name="search_and_click",
            action_code=action_code,
            timeout=timeout + 10,
            max_retries=1,
        )

        if exec_result["success"]:
            data = exec_result.get("data", {})
            should_push_frame = push_frame if push_frame is not None else True
            browser_frame = None
            if should_push_frame:
                browser_frame = await self._capture_frame(conversation_id=conversation_id)
            return ToolResult(output=f"已点击: {data.get('clicked')} (尝试 {attempts} 次)", browser_frame=browser_frame)
        return ToolResult(output=f"搜索点击失败: {exec_result['error']}")


__all__ = ["BrowserUseTool"]
