from abc import ABC, abstractmethod
from typing import Any, Dict, Optional, TYPE_CHECKING
from pydantic import BaseModel

if TYPE_CHECKING:
    from ..db.models import AgentTool


class ToolExecutionRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any]


class ToolExecutionResponse(BaseModel):
    status: str  # 'success' or 'error'
    content: str
    error_message: Optional[str] = None


class AbstractToolAdapter(ABC):
    @abstractmethod
    async def execute(
            self,
            tool_config: "AgentTool",
            request: ToolExecutionRequest,
    ) -> ToolExecutionResponse:
        pass
