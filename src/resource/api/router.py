from fastapi import APIRouter, HTTPException

from src._shared.kernel.responses import StandardResponse, success_response
from src._shared.utils.logger import get_logger
from src.resource.application.resource_service import resource_service
from src.resource.infrastructure.persistence.models import Resource
from .schemas import PresignRequest, PresignResponse, ResourceCreateRequest, ResourceResponse
from ..._shared.kernel.context_var import user_info

logger = get_logger(__name__)
router = APIRouter(prefix="/resources", tags=["resources"])


def _to_response(resource: Resource, preview_url: str) -> ResourceResponse:
    return ResourceResponse(
        resource_id=resource.file_id,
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
):
    user_id = user_info.get().user_id
    result = resource_service.presign_upload(user_id, req.filename, req.content_type)
    return success_response(data=PresignResponse(**result))


@router.post("", response_model=StandardResponse[ResourceResponse])
async def create_resource(
        req: ResourceCreateRequest,
):
    try:
        user_id = user_info.get().user_id
        resource = await resource_service.create_resource(
            storage_key=req.storage_key,
            filename=req.filename,
            content_type=req.content_type,
            size=req.size,
            user_id=user_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    preview_url = resource_service.get_preview_url(resource)
    return success_response(data=_to_response(resource, preview_url))


@router.get("/{resource_id}", response_model=StandardResponse[ResourceResponse])
async def get_resource(
        resource_id: str,
):
    resource = await resource_service.get_resource(resource_id)
    if not resource:
        raise HTTPException(status_code=404, detail="资源不存在")
    preview_url = resource_service.get_preview_url(resource)
    return success_response(data=_to_response(resource, preview_url))


@router.delete("/{resource_id}", response_model=StandardResponse)
async def delete_resource(
        resource_id: str,
):
    deleted = await resource_service.delete_resource(resource_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="资源不存在")
    return success_response(message="删除成功")
