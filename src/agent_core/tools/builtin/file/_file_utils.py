"""文件类工具共享工具函数"""

SANDBOX_WORKSPACE_PREFIX = "home/workspace/"


def validate_sandbox_path(path: str) -> tuple[bool, str]:
    """验证并规范化沙箱内文件路径

    Args:
        path: 用户提供的路径（相对或绝对）

    Returns:
        (是否有效, 规范化后的绝对路径)

    Raises:
        ValueError: 路径包含 '..' 等非法字符
    """
    path = path.lstrip("/")
    if ".." in path:
        raise ValueError("路径不能包含 '..'")
    if not path.startswith(SANDBOX_WORKSPACE_PREFIX):
        path = f"{SANDBOX_WORKSPACE_PREFIX}{path}"
    return True, f"/{path}"
