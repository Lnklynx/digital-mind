"""Pytest 共享 fixtures 和配置"""
import asyncio
import os
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
from _pytest.monkeypatch import MonkeyPatch
from pydantic_settings import SettingsConfigDict

os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")


@pytest.fixture(scope="session")
def event_loop():
    """创建事件循环供所有测试使用"""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def mock_settings():
    """模拟设置对象"""
    from src._infrastructure.config import Settings

    return Settings(
        app_env="testing",
        debug=True,
        database_url="sqlite+aiosqlite:///:memory:",
        redis_url="redis://localhost:6379/15",
    )


@pytest.fixture
def mock_llm_response():
    """模拟 LLM 响应"""
    from src._infrastructure.llm.domain.base import ModelResponse
    from src._shared.domain.usage import TokenUsage

    return ModelResponse(
        content="Test response",
        reasoning_content="",
        tool_calls=[],
        usage=TokenUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15),
        extra={},
    )


@pytest.fixture
def mock_llm_request():
    """模拟 LLM 请求"""
    from src._infrastructure.llm.domain.messages import UserMessage
    from src._infrastructure.llm.domain.requests import LLMRequest

    return LLMRequest(
        model="gpt-4o-mini",
        messages=[UserMessage(content="Hello")],
        temperature=0.7,
    )


@pytest.fixture
async def mock_db_session():
    """模拟数据库会话"""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    return session


@pytest.fixture
def mock_redis():
    """模拟 Redis 客户端"""
    redis = AsyncMock()
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock(return_value=True)
    redis.delete = AsyncMock(return_value=1)
    return redis


@pytest.fixture
def sample_conversation():
    """样例会话数据"""
    from src.conversation.domain import Conversation, ConversationStatus

    return Conversation(
        id="conv-123",
        user_id="user-456",
        title="测试会话",
        status=ConversationStatus.ACTIVE,
        created_at=None,
        updated_at=None,
    )


@pytest.fixture
def sample_task():
    """样例任务数据"""
    from src.conversation.domain import Task, TaskStatus

    return Task(
        id="task-123",
        conversation_id="conv-123",
        user_id="user-456",
        content="测试任务",
        status=TaskStatus.PENDING,
        created_at=None,
        updated_at=None,
    )


@pytest.fixture
def sample_agent_config():
    """样例 Agent 配置"""
    from src.agent_core.agent.domain.agent_config_repo import AgentConfig

    return AgentConfig(
        id="config-123",
        name="test-agent",
        model="gpt-4o-mini",
        max_iterations=10,
        temperature=0.7,
        tools=[],
    )


@pytest.fixture
def patch_dependencies(monkeypatch: MonkeyPatch):
    """批量注入模拟依赖"""
    from src._infrastructure.config import get_settings

    monkeypatch.setattr(get_settings, "__wrapped__", lambda: mock_settings())
