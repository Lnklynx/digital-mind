from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4


class TaskStatus(str, Enum):
    PENDING = "pending"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class TaskType(str, Enum):
    BASH = "bash"
    FILE_READ = "file_read"
    FILE_WRITE = "file_write"


@dataclass
class CoworkTask:
    session_id: str
    task_type: TaskType
    payload: dict[str, Any]
    task_id: str = field(default_factory=lambda: uuid4().hex)
    status: TaskStatus = TaskStatus.PENDING
    result: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "session_id": self.session_id,
            "task_type": self.task_type.value,
            "payload": self.payload,
            "status": self.status.value,
            "result": self.result,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CoworkTask":
        return cls(
            task_id=data["task_id"],
            session_id=data["session_id"],
            task_type=TaskType(data["task_type"]),
            payload=data["payload"],
            status=TaskStatus(data["status"]),
            result=data.get("result"),
        )
