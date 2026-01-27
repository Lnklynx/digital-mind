"""Token 用量看板 API"""
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional, List

from fastapi import APIRouter, Query
from pydantic import BaseModel

from src._shared.kernel.responses import StandardResponse, success_response
from src.usage.application.usage_service import usage_service

router = APIRouter(prefix="/usage", tags=["usage"])


class TimeRange(str, Enum):
    """时间范围预设选项"""
    TODAY = "today"
    YESTERDAY = "yesterday"
    WEEK = "week"
    CUSTOM = "custom"


def get_time_range(
        time_range: TimeRange,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
) -> tuple[Optional[datetime], Optional[datetime]]:
    """根据时间范围预设计算起止时间"""
    now = datetime.now()

    if time_range == TimeRange.TODAY:
        # 今天：从今天 00:00:00 到现在
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = now
    elif time_range == TimeRange.YESTERDAY:
        # 昨天：从昨天 00:00:00 到昨天 23:59:59
        yesterday = now - timedelta(days=1)
        start = yesterday.replace(hour=0, minute=0, second=0, microsecond=0)
        end = yesterday.replace(hour=23, minute=59, second=59, microsecond=999999)
    elif time_range == TimeRange.WEEK:
        # 最近一周：从7天前 00:00:00 到现在
        week_ago = now - timedelta(days=7)
        start = week_ago.replace(hour=0, minute=0, second=0, microsecond=0)
        end = now
    else:  # CUSTOM
        # 自定义：使用传入的 start_time 和 end_time
        start = start_time
        end = end_time

    return start, end


class UsageSummaryResponse(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int
    cache_creation_tokens: int
    call_count: int


class ModelUsageResponse(BaseModel):
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int
    cache_creation_tokens: int
    call_count: int


class SceneUsageResponse(BaseModel):
    scene: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int
    cache_creation_tokens: int
    call_count: int


class ConversationUsageResponse(BaseModel):
    conversation_id: str
    title: Optional[str]
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    call_count: int
    last_used_at: datetime


class UsageDetailResponse(BaseModel):
    id: int
    task_id: Optional[str]
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int
    cache_creation_tokens: int
    iteration: Optional[int]
    scene: Optional[str]
    created_at: datetime


class DailyTrendResponse(BaseModel):
    date: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cached_tokens: int
    cache_creation_tokens: int
    call_count: int


@router.get(
    "/summary",
    response_model=StandardResponse[UsageSummaryResponse],
    summary="获取用量总览",
)
async def get_usage_summary(
        time_range: TimeRange = Query(TimeRange.TODAY, description="时间范围：today/yesterday/week/custom"),
        start_time: Optional[datetime] = Query(None, description="开始时间（time_range=custom时使用）"),
        end_time: Optional[datetime] = Query(None, description="结束时间（time_range=custom时使用）"),
) -> StandardResponse:
    start, end = get_time_range(time_range, start_time, end_time)
    data = await usage_service.get_global_summary(start, end)
    return success_response(data=UsageSummaryResponse(**data))


@router.get(
    "/by-model",
    response_model=StandardResponse[List[ModelUsageResponse]],
    summary="按模型统计用量",
)
async def get_usage_by_model(
        time_range: TimeRange = Query(TimeRange.TODAY, description="时间范围：today/yesterday/week/custom"),
        start_time: Optional[datetime] = Query(None, description="开始时间（time_range=custom时使用）"),
        end_time: Optional[datetime] = Query(None, description="结束时间（time_range=custom时使用）"),
) -> StandardResponse:
    start, end = get_time_range(time_range, start_time, end_time)
    data = await usage_service.get_usage_by_model(start, end)
    return success_response(data=[ModelUsageResponse(**item) for item in data])


@router.get(
    "/by-scene",
    response_model=StandardResponse[List[SceneUsageResponse]],
    summary="按场景统计用量",
)
async def get_usage_by_scene(
        time_range: TimeRange = Query(TimeRange.TODAY, description="时间范围：today/yesterday/week/custom"),
        start_time: Optional[datetime] = Query(None, description="开始时间（time_range=custom时使用）"),
        end_time: Optional[datetime] = Query(None, description="结束时间（time_range=custom时使用）"),
) -> StandardResponse:
    start, end = get_time_range(time_range, start_time, end_time)
    data = await usage_service.get_usage_by_scene(start, end)
    return success_response(data=[SceneUsageResponse(**item) for item in data])


@router.get(
    "/conversations",
    response_model=StandardResponse[List[ConversationUsageResponse]],
    summary="获取会话用量排行",
)
async def get_conversation_usage_list(
        limit: int = Query(20, ge=1, le=100, description="每页数量"),
        offset: int = Query(0, ge=0, description="偏移量"),
) -> StandardResponse:
    data = await usage_service.get_conversation_usage_list(limit, offset)
    return success_response(data=[ConversationUsageResponse(**item) for item in data])


@router.get(
    "/conversations/{conversation_id}",
    response_model=StandardResponse[List[UsageDetailResponse]],
    summary="获取会话用量详情",
)
async def get_conversation_usage_detail(
        conversation_id: str,
) -> StandardResponse:
    data = await usage_service.get_conversation_usage_detail(conversation_id)
    return success_response(data=[UsageDetailResponse(**item) for item in data])


@router.get(
    "/trend",
    response_model=StandardResponse[List[DailyTrendResponse]],
    summary="获取每日用量趋势",
)
async def get_daily_trend(
        days: int = Query(30, ge=1, le=365, description="天数"),
) -> StandardResponse:
    data = await usage_service.get_daily_trend(days)
    return success_response(data=[DailyTrendResponse(**item) for item in data])
