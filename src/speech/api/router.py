from fastapi import APIRouter, Depends, File, Form, UploadFile

from src._shared.kernel.responses import StandardResponse, success_response
from src._interfaces.api.dependencies import get_speech_service, get_storage, get_current_user_id
from src.speech.application.speech_service import SpeechService
from .schemas import (
    TranscribeResponse,
    TranscribeFromUrlRequest,
    PresignUploadRequest,
    PresignUploadResponse,
)

router = APIRouter(prefix="/speech", tags=["speech"])


@router.post("/transcribe", response_model=StandardResponse[TranscribeResponse])
async def transcribe(
        file: UploadFile = File(...),
        language: str | None = Form(None),
        service: SpeechService = Depends(get_speech_service),
):
    """
    上传音频文件进行语音识别

    - **file**: 音频文件（支持 WAV、MP3 等格式）
    - **language**: 语言代码（可选，如 'zh', 'en'）
    """
    audio_data = await file.read()
    result = await service.transcribe(audio_data, language)
    return success_response(data=TranscribeResponse(text=result.text))


@router.post("/transcribe-from-url", response_model=StandardResponse[TranscribeResponse])
async def transcribe_from_url(
        request: TranscribeFromUrlRequest,
        service: SpeechService = Depends(get_speech_service),
):
    """
    通过音频 URL 进行语音识别（推荐使用此接口）

    前端流程：
    1. 调用 /speech/presign-upload 获取预签名上传 URL
    2. 前端直接上传音频到 OSS
    3. 使用返回的 public_url 调用此接口进行识别

    - **audio_url**: 音频文件的公网 URL（必须可公开访问）
    - **language**: 语言代码（可选，如 'zh', 'en'）
    """
    result = await service.transcribe_from_url(request.audio_url, request.language)
    return success_response(data=TranscribeResponse(text=result.text))


@router.post("/presign-upload", response_model=StandardResponse[PresignUploadResponse])
async def presign_upload(
        request: PresignUploadRequest,
        user_id: int = Depends(get_current_user_id),
):
    """
    获取音频上传的预签名 URL

    返回的 upload_url 可以用于直接上传音频文件到 OSS，
    上传完成后使用 public_url 调用 /transcribe-from-url 进行识别

    - **filename**: 文件名
    - **content_type**: 内容类型（默认 audio/wav）
    """
    storage = get_storage()

    # 检查是否有 get_public_url 方法（OSS 存储）
    if not hasattr(storage, 'get_public_url'):
        raise ValueError("当前存储不支持公网访问，请配置 OSS")

    # 生成唯一的存储键
    storage_key = storage.generate_key(user_id, request.filename)

    # 生成预签名上传 URL
    upload_url = storage.presign_put(storage_key, request.content_type)

    # 生成公网访问 URL
    public_url = storage.get_public_url(storage_key)

    return success_response(data=PresignUploadResponse(
        upload_url=upload_url,
        storage_key=storage_key,
        public_url=public_url,
        expires_in=3600,
    ))
