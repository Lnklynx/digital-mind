from app import settings
from src.tools.core.tool import Tool
from src.tools.context import ToolResult
from src.cowork.domain.task import TaskType
from src.cowork.application.cowork_service import CoworkService
from src.cowork.infrastructure.persistence.task_repo import TaskRepo


class RemoteFileTool(Tool):
    name = "remote_file"
    description = "在用户本地 PC 上读取或写入文件"
    parameters = {
        "type": "object",
        "properties": {
            "operation": {"type": "string", "enum": ["read", "write"], "description": "操作类型"},
            "path": {"type": "string", "description": "文件路径"},
            "content": {"type": "string", "description": "写入内容（仅 write 操作需要）"},
            "encoding": {"type": "string", "description": "文件编码", "default": "utf-8"},
        },
        "required": ["operation", "path"],
    }
    category = "cowork"

    def __init__(self, session_id: str):
        self._session_id = session_id
        repo = TaskRepo(redis_url=settings.redis_url)
        self._service = CoworkService(repo)

    async def execute(self, **kwargs) -> ToolResult:
        operation = kwargs.get("operation")
        path = kwargs.get("path")
        content = kwargs.get("content", "")
        encoding = kwargs.get("encoding", "utf-8")

        task_type = TaskType.FILE_READ if operation == "read" else TaskType.FILE_WRITE
        payload = {"path": path, "encoding": encoding}
        if operation == "write":
            payload["content"] = content

        result = await self._service.submit_task(
            session_id=self._session_id,
            task_type=task_type,
            payload=payload,
            timeout=60,
        )

        if result["status"] == "completed":
            if operation == "read":
                return ToolResult(output=result["result"].get("content", ""))
            else:
                return ToolResult(output="文件写入成功")
        elif result["status"] == "rejected":
            return ToolResult(output="用户拒绝执行此操作")
        else:
            return ToolResult(output=f"操作失败: {result['result']}")
