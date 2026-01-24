import json
import redis.asyncio as aioredis
from src.cowork.domain.task import CoworkTask, TaskStatus
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class TaskRepo:
    def __init__(self, redis_url: str = "redis://localhost:6379/0"):
        self._redis = aioredis.from_url(redis_url, decode_responses=True)
        self._key_prefix = "cowork:task:"
        self._queue_prefix = "cowork:queue:"

    def _task_key(self, task_id: str) -> str:
        return f"{self._key_prefix}{task_id}"

    def _queue_key(self, session_id: str) -> str:
        return f"{self._queue_prefix}{session_id}"

    async def create_task(self, task: CoworkTask, ttl: int = 3600) -> None:
        key = self._task_key(task.task_id)
        await self._redis.set(key, json.dumps(task.to_dict()), ex=ttl)
        await self._redis.lpush(self._queue_key(task.session_id), task.task_id)

    async def get_task(self, task_id: str) -> CoworkTask | None:
        data = await self._redis.get(self._task_key(task_id))
        return CoworkTask.from_dict(json.loads(data)) if data else None

    async def get_pending_tasks(self, session_id: str) -> list[CoworkTask]:
        queue_key = self._queue_key(session_id)
        task_ids = await self._redis.lrange(queue_key, 0, -1)
        tasks = []
        for task_id in task_ids:
            task = await self.get_task(task_id)
            if task and task.status == TaskStatus.PENDING:
                tasks.append(task)
        return tasks

    async def update_task_status(self, task_id: str, status: TaskStatus) -> None:
        task = await self.get_task(task_id)
        if task:
            task.status = status
            await self._redis.set(self._task_key(task_id), json.dumps(task.to_dict()), keepttl=True)

    async def set_task_result(self, task_id: str, result: dict, status: TaskStatus) -> None:
        task = await self.get_task(task_id)
        if task:
            task.result = result
            task.status = status
            await self._redis.set(self._task_key(task_id), json.dumps(task.to_dict()), keepttl=True)
            await self._redis.lrem(self._queue_key(task.session_id), 1, task_id)

    async def close(self) -> None:
        await self._redis.close()
