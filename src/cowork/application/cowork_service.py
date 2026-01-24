import asyncio
import json
import time
from typing import Any
from src.cowork.domain.task import CoworkTask, TaskStatus, TaskType
from src.cowork.infrastructure.persistence.task_repo import TaskRepo
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class CoworkService:
    def __init__(self, task_repo: TaskRepo):
        self._repo = task_repo
        self._redis = task_repo._redis

    async def submit_task(
            self,
            session_id: str,
            task_type: TaskType,
            payload: dict[str, Any],
            timeout: float = 300,
    ) -> dict[str, Any]:
        """提交任务并等待结果（阻塞）"""
        task = CoworkTask(session_id=session_id, task_type=task_type, payload=payload)
        await self._repo.create_task(task)
        logger.info(f"Task created: {task.task_id}")

        start = asyncio.get_event_loop().time()
        while True:
            current_task = await self._repo.get_task(task.task_id)
            if not current_task:
                raise RuntimeError(f"Task {task.task_id} not found")

            if current_task.status in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.REJECTED):
                return {
                    "status": current_task.status.value,
                    "result": current_task.result,
                }

            if asyncio.get_event_loop().time() - start > timeout:
                raise TimeoutError(f"Task {task.task_id} timed out")

            await asyncio.sleep(0.5)

    async def poll_tasks(self, session_id: str) -> list[dict[str, Any]]:
        """供本地代理轮询待执行任务"""
        # 更新心跳（5秒过期）
        await self._redis.set(f"cowork:heartbeat:{session_id}", "1", ex=5)

        tasks = await self._repo.get_pending_tasks(session_id)
        return [t.to_dict() for t in tasks]

    async def report_result(self, task_id: str, result: dict[str, Any], success: bool) -> None:
        """接收执行结果"""
        status = TaskStatus.COMPLETED if success else TaskStatus.FAILED
        await self._repo.set_task_result(task_id, result, status)
        logger.info(f"Task {task_id} result reported: {status.value}")

    async def reject_task(self, task_id: str) -> None:
        """用户拒绝执行"""
        await self._repo.set_task_result(task_id, {"reason": "rejected by user"}, TaskStatus.REJECTED)
        logger.info(f"Task {task_id} rejected")

    async def push_auth_request(self, task_id: str, request_data: dict[str, Any]) -> None:
        """推送授权请求到 Redis Stream"""
        stream_key = f"auth:request:{request_data['conversation_uid']}"
        await self._redis.xadd(stream_key, {
            "task_id": task_id,
            "data": json.dumps(request_data)
        })
        await self._redis.expire(stream_key, 3600)  # 1小时过期

    async def wait_auth_response(self, task_id: str, timeout: float = 60) -> dict[str, Any]:
        """等待授权响应（轮询）"""
        key = f"auth:response:{task_id}"
        start = time.time()
        while time.time() - start < timeout:
            result = await self._redis.get(key)
            if result:
                await self._redis.delete(key)  # 读取后删除
                return json.loads(result)
            await asyncio.sleep(0.5)
        raise TimeoutError("Authorization timeout")

    async def save_auth_response(self, task_id: str, response: dict[str, Any]) -> None:
        """保存授权响应"""
        key = f"auth:response:{task_id}"
        await self._redis.set(key, json.dumps(response), ex=300)  # 5分钟过期

    async def poll_auth_requests(self, conversation_uid: str) -> list[dict[str, Any]]:
        """轮询授权请求（供 SSE 使用）"""
        stream_key = f"auth:request:{conversation_uid}"
        # 读取 Stream 中的新消息
        messages = await self._redis.xread({stream_key: "0"}, count=10)
        # 解析并删除已读消息
        requests = []
        for stream, msg_list in messages:
            for msg_id, data in msg_list:
                requests.append({
                    "task_id": data["task_id"],
                    **json.loads(data["data"])
                })
                await self._redis.xdel(stream_key, msg_id)
        return requests

    async def is_client_connected(self, session_id: str) -> bool:
        """检查客户端是否连接（5秒内有轮询请求）"""
        key = f"cowork:heartbeat:{session_id}"
        heartbeat = await self._redis.get(key)
        return heartbeat is not None
