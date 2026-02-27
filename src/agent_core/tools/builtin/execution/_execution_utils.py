"""执行类工具共享逻辑"""

import json
from typing import Any


def format_execution_output(result: Any) -> str:
    """格式化沙箱执行结果为 ToolResult 输出文本"""
    output = result.stdout or "(无输出)" if result.success else f"[错误] {result.error or '执行失败'}"
    if result.stderr:
        output += f"\n[stderr] {result.stderr}"
    return output


def build_execution_raw_output(result: Any, **extra: Any) -> str:
    """构建执行结果的 raw_output JSON"""
    data = {
        "success": result.success,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "error": getattr(result, "error", None),
        **extra,
    }
    return json.dumps(data, ensure_ascii=False)
