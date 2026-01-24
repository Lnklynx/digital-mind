import logging

from fastapi import APIRouter, Depends, HTTPException

from src._shared.kernel.responses import StandardResponse, success_response
from src._interfaces.api.dependencies import get_current_user_id, get_resource_service
from src.resource.infrastructure.persistence.models import Resource
from src.resource.application.resource_service import ResourceService
from .schemas import PresignRequest, PresignResponse, ResourceCreateRequest, ResourceResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/resources", tags=["resources"])


def _to_response(resource: Resource, preview_url: str) -> ResourceResponse:
    return ResourceResponse(
        resource_uid=resource.resource_uid,
        filename=resource.filename,
        content_type=resource.content_type,
        size=resource.size,
        resource_type=resource.resource_type.value,
        preview_url=preview_url,
        created_at=resource.created_at,
    )


@router.post("/presign", response_model=StandardResponse[PresignResponse])
def presign_upload(
    req: PresignRequest,
    user_id: int = Depends(get_current_user_id),
    service: ResourceService = Depends(get_resource_service),
):
    result = service.presign_upload(user_id, req.filename, req.content_type)
    return success_response(data=PresignResponse(**result))


@router.post("", response_model=StandardResponse[ResourceResponse])
async def create_resource(
    req: ResourceCreateRequest,
    user_id: int = Depends(get_current_user_id),
    service: ResourceService = Depends(get_resource_service),
):
    try:
        resource = await service.create_resource(
            storage_key=req.storage_key,
            filename=req.filename,
            content_type=req.content_type,
            size=req.size,
            user_id=user_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    preview_url = service.get_preview_url(resource)
    return success_response(data=_to_response(resource, preview_url))


@router.get("/{resource_uid}", response_model=StandardResponse[ResourceResponse])
async def get_resource(
    resource_uid: str,
    service: ResourceService = Depends(get_resource_service),
):
    resource = await service.get_resource(resource_uid)
    if not resource:
        raise HTTPException(status_code=404, detail="资源不存在")
    preview_url = service.get_preview_url(resource)
    return success_response(data=_to_response(resource, preview_url))


@router.delete("/{resource_uid}", response_model=StandardResponse)
async def delete_resource(
    resource_uid: str,
    service: ResourceService = Depends(get_resource_service),
):
    deleted = await service.delete_resource(resource_uid)
    if not deleted:
        raise HTTPException(status_code=404, detail="资源不存在")
    return success_response(message="删除成功")

