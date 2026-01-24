import asyncio
import httpx
from client.executor import execute_task
from client.confirmation import confirm_task, confirm_task_remote


class CoworkClient:
    def __init__(self, server_url: str, session_id: str, poll_interval: float = 1.0, use_remote_auth: bool = True):
        self.server_url = server_url.rstrip("/")
        self.session_id = session_id
        self.poll_interval = poll_interval
        self.use_remote_auth = use_remote_auth
        self._running = False

    async def poll_tasks(self) -> list[dict]:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.server_url}/api/cowork/tasks/{self.session_id}")
            resp.raise_for_status()
            return resp.json()["data"]["tasks"]

    async def report_result(self, task_id: str, result: dict, success: bool) -> None:
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{self.server_url}/api/cowork/tasks/{task_id}/result",
                json={"result": result, "success": success},
            )

    async def report_rejected(self, task_id: str) -> None:
        async with httpx.AsyncClient() as client:
            await client.post(f"{self.server_url}/api/cowork/tasks/{task_id}/reject")

    async def run(self) -> None:
        self._running = True
        print(f"Cowork client started. Session: {self.session_id}")
        print(f"Polling {self.server_url}...")
        print(f"Authorization mode: {'Remote (Web)' if self.use_remote_auth else 'Local (Terminal)'}")

        while self._running:
            try:
                tasks = await self.poll_tasks()
                for task in tasks:
                    # 使用远程授权或终端授权
                    if self.use_remote_auth:
                        approved = await confirm_task_remote(task, self.server_url)
                    else:
                        approved = await confirm_task(task)

                    if approved:
                        result, success = await execute_task(task)
                        await self.report_result(task["task_id"], result, success)
                    else:
                        await self.report_rejected(task["task_id"])
            except httpx.HTTPError as e:
                print(f"HTTP error: {e}")
            except Exception as e:
                print(f"Error: {e}")

            await asyncio.sleep(self.poll_interval)

    def stop(self) -> None:
        self._running = False
