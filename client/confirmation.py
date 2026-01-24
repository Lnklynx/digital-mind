import asyncio
import httpx

# 存储"始终允许"的任务类型
_always_allow: set[str] = set()


def _format_task(task: dict) -> str:
    """格式化任务显示"""
    task_type = task["task_type"]
    payload = task["payload"]

    if task_type == "bash":
        return f"[BASH] {payload['command']}"
    elif task_type == "file_read":
        return f"[READ] {payload['path']}"
    elif task_type == "file_write":
        return f"[WRITE] {payload['path']}"
    return f"[{task_type}] {payload}"


def _extract_conversation_uid(session_id: str) -> str:
    """从 session_id 提取 conversation_uid

    session_id 格式: cowork:{user_id}:{conversation_uid}
    """
    parts = session_id.split(":")
    return parts[2] if len(parts) >= 3 else session_id


async def confirm_task_remote(task: dict, server_url: str) -> bool:
    """远程授权（通过后端 API）"""
    task_id = task["task_id"]
    conversation_uid = _extract_conversation_uid(task["session_id"])

    # 构造授权请求
    auth_request = {
        "conversation_uid": conversation_uid,
        "task_type": task["task_type"],
        "task_description": _format_task(task),
        "payload": task["payload"]
    }

    print(f"Requesting authorization for: {auth_request['task_description']}")

    # 调用授权 API（阻塞等待用户在 Web 确认）
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(
                f"{server_url}/api/cowork/tasks/{task_id}/request-auth",
                json=auth_request,
                timeout=120.0  # 等待用户确认，超时 2 分钟
            )
            resp.raise_for_status()
            result = resp.json()["data"]

            # 处理"始终允许"策略
            if result.get("always_allow"):
                _always_allow.add(task["task_type"])
                print(f"Will auto-approve all '{task['task_type']}' tasks in this session")

            return result["approved"]
        except httpx.TimeoutException:
            print("Authorization timeout")
            return False
        except Exception as e:
            print(f"Authorization request failed: {e}")
            return False


async def confirm_task(task: dict) -> bool:
    """终端交互式确认，返回是否批准执行"""
    task_type = task["task_type"]

    if task_type in _always_allow:
        print(f"Auto-approved: {_format_task(task)}")
        return True

    print("\n" + "=" * 50)
    print(f"Task: {_format_task(task)}")
    print("=" * 50)

    loop = asyncio.get_event_loop()
    response = await loop.run_in_executor(None, lambda: input("[Y]es / [N]o / [A]lways allow this type: ").strip().lower())

    if response in ("y", "yes", ""):
        return True
    elif response in ("a", "always"):
        _always_allow.add(task_type)
        print(f"Will auto-approve all '{task_type}' tasks")
        return True
    else:
        return False
