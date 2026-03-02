"""LangSmith 追踪配置"""
import os

from src._infrastructure.config import get_settings

_initialized = False


def init_tracing():
    """初始化 LangSmith 追踪

    Returns:
        是否成功初始化
    """
    global _initialized
    if _initialized:
        return True

    settings = get_settings()
    if not settings.langsmith.langsmith_tracing or not settings.langsmith.langsmith_api_key:
        return False

    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = settings.langsmith.langsmith_api_key
    os.environ["LANGSMITH_PROJECT"] = settings.langsmith.langsmith_project
    os.environ["LANGSMITH_ENDPOINT"] = settings.langsmith.langsmith_endpoint

    _initialized = True
    return True


def is_tracing_enabled() -> bool:
    """检查追踪是否启用"""
    settings = get_settings()
    return settings.langsmith.langsmith_tracing and bool(settings.langsmith.langsmith_api_key)
