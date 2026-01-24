from app import settings
from src.tools.core.tool import Tool
from src.tools.context import ToolResult
from src.cowork.domain.task import TaskType
from src.cowork.application.cowork_service import CoworkService
from src.cowork.infrastructure.persistence.task_repo import TaskRepo


class RemoteBashTool(Tool):
    name = "remote_bash"
    description = "在用户本地 PC 上执行 bash 命令"
    parameters = {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "要执行的命令"},
            "working_dir": {"type": "string", "description": "工作目录", "default": "."},
            "timeout": {"type": "integer", "description": "超时时间（秒）", "default": 60},
        },
        "required": ["command"],
    }
    category = "cowork"

    def __init__(self, session_id: str):
        self._session_id = session_id
        repo = TaskRepo(redis_url=settings.redis_url)
        self._service = CoworkService(repo)

    async def execute(self, **kwargs) -> ToolResult:
        command = kwargs.get("command")
        working_dir = kwargs.get("working_dir", ".")
        timeout = kwargs.get("timeout", 60)

        result = await self._service.submit_task(
            session_id=self._session_id,
            task_type=TaskType.BASH,
            payload={"command": command, "working_dir": working_dir, "timeout": timeout},
            timeout=timeout + 30,
        )

        if result["status"] == "completed":
            output = result["result"].get("stdout", "")
            stderr = result["result"].get("stderr", "")
            return ToolResult(output=output + (f"\nSTDERR: {stderr}" if stderr else ""))
        elif result["status"] == "rejected":
            return ToolResult(output="用户拒绝执行此命令")
        else:
            return ToolResult(output=f"执行失败: {result['result']}")
