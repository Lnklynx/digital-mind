from datetime import datetime

from pydantic import BaseModel, Field


class PresignRequest(BaseModel):
    filename: str
    content_type: str


class PresignResponse(BaseModel):
    upload_url: str
    storage_key: str
    expires_in: int


class ResourceCreateRequest(BaseModel):
    storage_key: str
    filename: str
    content_type: str
    size: int = Field(ge=0)


class ResourceResponse(BaseModel):
    resource_uid: str
    filename: str
    content_type: str
    size: int
    resource_type: str
    preview_url: str
    created_at: datetime

