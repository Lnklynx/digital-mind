"""TaskDomainService - 任务状态管理领域服务

封装任务状态转换的业务规则，独立于应用层和基础设施层。
"""
from dataclasses import dataclass
from enum import Enum

from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class TaskStatus(str, Enum):
    """任务状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    WAITING_USER = "waiting_user"
    CANCELLED = "cancelled"


@dataclass
class StateTransitionResult:
    """状态转换结果

    Attributes:
        allowed: 是否允许转换
        reason: 不允许转换的原因（如果allowed=False）
        side_effects: 转换产生的副作用描述（如需要清理资源等）
    """
    allowed: bool
    reason: str | None = None
    side_effects: list[str] | None = None


@dataclass
class TaskCreationRequest:
    """任务创建请求

    Attributes:
        conversation_uid: 会话UID
        agent_id: Agent ID
        resource_ids: 资源ID列表
        scope: 知识库范围配置
    """
    conversation_uid: str
    agent_id: str
    resource_ids: list[str] | None = None
    scope: dict | None = None


@dataclass
class TaskExtra:
    """任务额外信息

    封装任务的元数据。
    """
    agent_id: str
    resource_ids: list[str]
    resource_scope: dict | None = None
    pending_user_input: dict | None = None
    error_message: str | None = None

    def to_dict(self) -> dict:
        """转换为字典"""
        result = {
            "agent_id": self.agent_id,
            "resource_ids": self.resource_ids,
        }
        if self.resource_scope:
            result["resource_scope"] = self.resource_scope
        if self.pending_user_input:
            result["pending_user_input"] = self.pending_user_input
        if self.error_message:
            result["error_message"] = self.error_message
        return result

    @classmethod
    def from_dict(cls, data: dict) -> "TaskExtra":
        """从字典创建"""
        return cls(
            agent_id=data.get("agent_id", ""),
            resource_ids=data.get("resource_ids", []),
            resource_scope=data.get("resource_scope"),
            pending_user_input=data.get("pending_user_input"),
            error_message=data.get("error_message"),
        )


class TaskDomainService:
    """任务领域服务

    职责：
    1. 定义任务状态转换的业务规则
    2. 验证状态转换的合法性
    3. 管理任务元数据（extra信息）
    4. 封装任务相关的业务逻辑

    特点：
    - 无副作用（不执行实际的状态更新）
    - 纯业务规则判断
    - 可独立测试
    """

    # 允许的状态转换映射
    ALLOWED_TRANSITIONS = {
        TaskStatus.PENDING: {TaskStatus.RUNNING, TaskStatus.CANCELLED},
        TaskStatus.RUNNING: {
            TaskStatus.COMPLETED,
            TaskStatus.FAILED,
            TaskStatus.WAITING_USER,
            TaskStatus.CANCELLED,
        },
        TaskStatus.WAITING_USER: {
            TaskStatus.RUNNING,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
        },
        TaskStatus.COMPLETED: set(),  # 终态，不可转换
        TaskStatus.FAILED: set(),  # 终态，不可转换
        TaskStatus.CANCELLED: set(),  # 终态，不可转换
    }

    # 终态集合
    TERMINAL_STATES = {
        TaskStatus.COMPLETED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    }

    @classmethod
    def validate_creation(
            cls, request: TaskCreationRequest
    ) -> StateTransitionResult:
        """验证任务创建请求

        业务规则：
        1. conversation_uid 必须非空
        2. agent_id 必须非空

        Args:
            request: 任务创建请求

        Returns:
            验证结果
        """
        if not request.conversation_uid:
            return StateTransitionResult(
                allowed=False,
                reason="会话UID不能为空",
            )

        if not request.agent_id:
            return StateTransitionResult(
                allowed=False,
                reason="Agent ID不能为空",
            )

        return StateTransitionResult(allowed=True)

    @classmethod
    def validate_transition(
            cls,
            from_status: TaskStatus,
            to_status: TaskStatus,
    ) -> StateTransitionResult:
        """验证状态转换是否合法

        业务规则：
        1. 只能从当前状态转换到ALLOWED_TRANSITIONS中定义的目标状态
        2. 终态（COMPLETED/FAILED/CANCELLED）不允许再转换

        Args:
            from_status: 当前状态
            to_status: 目标状态

        Returns:
            转换验证结果
        """
        # 检查是否是终态
        if from_status in cls.TERMINAL_STATES:
            return StateTransitionResult(
                allowed=False,
                reason=f"任务已处于终态({from_status.value})，不允许状态转换",
            )

        # 检查转换是否在允许列表中
        allowed_next_states = cls.ALLOWED_TRANSITIONS.get(from_status, set())
        if to_status not in allowed_next_states:
            return StateTransitionResult(
                allowed=False,
                reason=f"不允许从{from_status.value}转换到{to_status.value}",
            )

        # 识别副作用
        side_effects = []
        if to_status in cls.TERMINAL_STATES:
            side_effects.append("需要清理任务资源")
            side_effects.append("需要取消事件订阅")

        return StateTransitionResult(
            allowed=True,
            side_effects=side_effects if side_effects else None,
        )

    @classmethod
    def can_start(cls, current_status: TaskStatus) -> bool:
        """判断任务是否可以启动

        业务规则：只有PENDING状态的任务可以启动

        Args:
            current_status: 当前状态

        Returns:
            是否可以启动
        """
        return current_status == TaskStatus.PENDING

    @classmethod
    def can_complete(cls, current_status: TaskStatus) -> bool:
        """判断任务是否可以完成

        业务规则：只有RUNNING状态的任务可以标记为完成

        Args:
            current_status: 当前状态

        Returns:
            是否可以完成
        """
        return current_status == TaskStatus.RUNNING

    @classmethod
    def can_fail(cls, current_status: TaskStatus) -> bool:
        """判断任务是否可以标记为失败

        业务规则：RUNNING或WAITING_USER状态的任务可以标记为失败

        Args:
            current_status: 当前状态

        Returns:
            是否可以失败
        """
        return current_status in {TaskStatus.RUNNING, TaskStatus.WAITING_USER}

    @classmethod
    def can_resume(cls, current_status: TaskStatus) -> bool:
        """判断任务是否可以恢复

        业务规则：只有WAITING_USER状态的任务可以恢复

        Args:
            current_status: 当前状态

        Returns:
            是否可以恢复
        """
        return current_status == TaskStatus.WAITING_USER

    @classmethod
    def can_cancel(cls, current_status: TaskStatus) -> bool:
        """判断任务是否可以取消

        业务规则：非终态的任务可以取消

        Args:
            current_status: 当前状态

        Returns:
            是否可以取消
        """
        return current_status not in cls.TERMINAL_STATES

    @classmethod
    def create_task_extra(
            cls,
            agent_id: str,
            resource_ids: list[str] | None = None,
            resource_scope: dict | None = None,
    ) -> TaskExtra:
        """创建任务额外信息

        Args:
            agent_id: Agent ID
            resource_ids: 资源ID列表
            resource_scope: 资源范围配置

        Returns:
            TaskExtra对象
        """
        return TaskExtra(
            agent_id=agent_id,
            resource_ids=resource_ids or [],
            resource_scope=resource_scope,
        )

    @classmethod
    def add_pending_user_input(
            cls,
            extra: TaskExtra,
            prompt: str,
            context: dict,
    ) -> TaskExtra:
        """添加待处理的用户输入信息

        Args:
            extra: 当前的TaskExtra
            prompt: 提示信息
            context: 上下文信息（如tool_call_id）

        Returns:
            更新后的TaskExtra
        """
        return TaskExtra(
            agent_id=extra.agent_id,
            resource_ids=extra.resource_ids,
            resource_scope=extra.resource_scope,
            pending_user_input={
                "prompt": prompt,
                "context": context,
            },
            error_message=extra.error_message,
        )

    @classmethod
    def add_error_message(
            cls,
            extra: TaskExtra,
            error_message: str,
    ) -> TaskExtra:
        """添加错误信息

        Args:
            extra: 当前的TaskExtra
            error_message: 错误信息

        Returns:
            更新后的TaskExtra
        """
        return TaskExtra(
            agent_id=extra.agent_id,
            resource_ids=extra.resource_ids,
            resource_scope=extra.resource_scope,
            pending_user_input=extra.pending_user_input,
            error_message=error_message,
        )

    @classmethod
    def get_next_status_for_result(
            cls,
            needs_user_input: bool,
            has_error: bool,
    ) -> TaskStatus:
        """根据执行结果确定下一个状态

        业务规则：
        1. 如果有错误 -> FAILED
        2. 如果需要用户输入 -> WAITING_USER
        3. 否则 -> COMPLETED

        Args:
            needs_user_input: 是否需要用户输入
            has_error: 是否有错误

        Returns:
            下一个状态
        """
        if has_error:
            return TaskStatus.FAILED
        elif needs_user_input:
            return TaskStatus.WAITING_USER
        else:
            return TaskStatus.COMPLETED

    @classmethod
    def should_cleanup(cls, status: TaskStatus) -> bool:
        """判断是否需要清理资源

        业务规则：进入终态时需要清理资源

        Args:
            status: 任务状态

        Returns:
            是否需要清理
        """
        return status in cls.TERMINAL_STATES

    @classmethod
    def log_transition(
            cls,
            task_id: str,
            from_status: TaskStatus,
            to_status: TaskStatus,
    ) -> None:
        """记录状态转换日志

        Args:
            task_id: 任务ID
            from_status: 原状态
            to_status: 新状态
        """
        logger.info(
            f"[TaskDomainService] 任务状态转换 | "
            f"task_id: {task_id}, "
            f"{from_status.value} -> {to_status.value}"
        )
