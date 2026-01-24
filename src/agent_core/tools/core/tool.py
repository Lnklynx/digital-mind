"""简化的工具系统 - Tool基类

移除了多层抽象，简化为单一的Tool接口。
所有工具（内置、自定义、外部）都实现这个接口。
"""
from abc import ABC, abstractmethod
from typing import Any, TYPE_CHECKING

from src._shared.utils.logger import get_logger

if TYPE_CHECKING:
    from src.agent_core.tools.context import ToolResult

logger = get_logger(__name__)


class Tool(ABC):
    """工具基类

    子类可以用类属性或 @property 定义 name/description/parameters。
    推荐使用类属性（更简洁），动态工具可用 @property。
    """

    name: str  # 子类定义
    description: str  # 子类定义
    parameters: dict[str, Any] = {}  # 可选
    allow_concurrent: bool = True
    category: str = "general"

    @abstractmethod
    async def execute(self, **kwargs) -> "ToolResult":
        """执行工具

        Args:
            **kwargs: 工具参数

        Returns:
            ToolResult对象，包含执行结果和元数据
        """
        pass
