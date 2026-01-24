from pydantic import BaseModel, HttpUrl


class TranscribeResponse(BaseModel):
    text: str


class TranscribeFromUrlRequest(BaseModel):
    """通过 URL 进行语音识别的请求"""
    audio_url: str
    language: str | None = None

    class Config:
        json_schema_extra = {
            "example": {
                "audio_url": "https://aether-resource.oss-cn-hangzhou.aliyuncs.com/audio/example.wav",
                "language": "zh"
            }
        }


class PresignUploadRequest(BaseModel):
    """获取预签名上传 URL 的请求"""
    filename: str
    content_type: str = "audio/wav"

    class Config:
        json_schema_extra = {
            "example": {
                "filename": "recording.wav",
                "content_type": "audio/wav"
            }
        }


class PresignUploadResponse(BaseModel):
    """预签名上传 URL 的响应"""
    upload_url: str
    storage_key: str
    public_url: str
    expires_in: int
