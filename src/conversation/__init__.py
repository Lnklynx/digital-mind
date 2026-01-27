"""Conversation 模块 - 支撑域

职责：会话、消息、任务管理，以及聊天编排
"""

# 仅导出核心 Domain 类型
from .domain import (
    TaskStatus,
    Task,
)

# 仅导出核心 Application 实例（单例）
from .application.conversation_service import convo_service
from .application.task_service import task_application_service
from .application.chatorchestrator import chat_orchestrator

__all__ = [
    "Task",
    "TaskStatus",
    "convo_service",
    "task_application_service",
    "chat_orchestrator",
]
