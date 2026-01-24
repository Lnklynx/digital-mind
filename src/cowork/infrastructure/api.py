from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel
from typing import Any
import asyncio
import json

from src.cowork.application.cowork_service import CoworkService
from src.cowork.infrastructure.persistence.task_repo import TaskRepo
from src._shared.kernel.responses import success_response

router = APIRouter()


def get_cowork_service() -> CoworkService:
    from app import settings

    repo = TaskRepo(redis_url=settings.redis_url)
    return CoworkService(repo)


class TaskResultRequest(BaseModel):
    result: dict[str, Any]
    success: bool


class AuthRequestData(BaseModel):
    """授权请求数据"""
    conversation_uid: str
    task_type: str
    task_description: str
    payload: dict[str, Any]


class AuthResponseData(BaseModel):
    """授权响应数据"""
    approved: bool
    always_allow: bool = False


@router.get("/cowork/tasks/{session_id}")
async def poll_tasks(
        session_id: str,
        service: CoworkService = Depends(get_cowork_service),
):
    """轮询待执行任务"""
    tasks = await service.poll_tasks(session_id)
    return success_response(data={"tasks": tasks})


@router.post("/cowork/tasks/{task_id}/result")
async def report_result(
        task_id: str,
        req: TaskResultRequest,
        service: CoworkService = Depends(get_cowork_service),
):
    """上报执行结果"""
    await service.report_result(task_id, req.result, req.success)
    return success_response(message="Result reported")


@router.post("/cowork/tasks/{task_id}/reject")
async def reject_task(
        task_id: str,
        service: CoworkService = Depends(get_cowork_service),
):
    """用户拒绝执行"""
    await service.reject_task(task_id)
    return success_response(message="Task rejected")


@router.post("/cowork/tasks/{task_id}/request-auth")
async def request_authorization(
        task_id: str,
        request: AuthRequestData,
        service: CoworkService = Depends(get_cowork_service),
):
    """客户端请求授权（替代终端确认）"""
    # 将授权请求推送到 Redis Stream
    await service.push_auth_request(task_id, request.dict())
    # 等待授权结果（轮询，超时 60 秒）
    try:
        result = await service.wait_auth_response(task_id, timeout=60)
        return success_response(data=result)
    except TimeoutError:
        return success_response(data={"approved": False, "timeout": True})


@router.post("/cowork/auth/{task_id}/response")
async def submit_authorization(
        task_id: str,
        response: AuthResponseData,
        service: CoworkService = Depends(get_cowork_service),
):
    """前端提交授权结果"""
    await service.save_auth_response(task_id, response.dict())
    return success_response(message="Authorization recorded")


async def auth_event_generator(conversation_uid: str, service: CoworkService):
    """SSE 事件生成器：推送授权请求"""
    while True:
        requests = await service.poll_auth_requests(conversation_uid)
        for req in requests:
            yield f"event: auth_request\ndata: {json.dumps(req, ensure_ascii=False)}\n\n"
        await asyncio.sleep(0.5)


@router.get("/cowork/auth-stream/{conversation_uid}")
async def auth_stream(
        conversation_uid: str,
        service: CoworkService = Depends(get_cowork_service)
):
    """SSE 流：推送授权请求到前端"""
    return StreamingResponse(
        auth_event_generator(conversation_uid, service),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
    )


@router.get("/cowork/health/{session_id}")
async def check_client_health(
        session_id: str,
        service: CoworkService = Depends(get_cowork_service)
):
    """检查客户端是否在线"""
    is_connected = await service.is_client_connected(session_id)
    return success_response(data={"connected": is_connected})


@router.get("/cowork/startup-script/{session_id}")
async def download_startup_script(
        session_id: str,
        request: Request,
        platform: str = "auto"
):
    """生成自启动脚本"""
    # 获取服务器地址
    server_url = str(request.base_url).rstrip("/")

    # 检测平台
    if platform == "auto":
        user_agent = request.headers.get("User-Agent", "").lower()
        if "windows" in user_agent:
            platform = "windows"
        else:
            platform = "unix"

    if platform == "windows":
        # Windows .bat 脚本
        script = f"""@echo off
echo Starting Cowork Client...
python -m client --server {server_url} --session {session_id}
pause
"""
        return Response(
            content=script,
            media_type="application/x-bat",
            headers={"Content-Disposition": f"attachment; filename=start_cowork_{session_id}.bat"}
        )
    else:
        # macOS/Linux .sh 脚本
        script = f"""#!/bin/bash
echo "Starting Cowork Client..."
python -m client --server {server_url} --session {session_id}
"""
        return Response(
            content=script,
            media_type="application/x-sh",
            headers={"Content-Disposition": f"attachment; filename=start_cowork_{session_id}.sh"}
        )
