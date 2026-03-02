from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import Optional
import json
import asyncio

from src.voice.application.voice_activation_service import VoiceActivationService
from src.voice.infrastructure.audio_stream import AudioStreamReader
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/voice", tags=["voice"])


class VoiceWebSocketHandler:
    def __init__(self, voice_service: VoiceActivationService):
        self._voice_service = voice_service
        self._active_connections: dict[str, tuple[WebSocket, str]] = {}

    async def handle_connection(self, websocket: WebSocket, user_id: Optional[str] = None):
        await websocket.accept()
        connection_id = f"{user_id or 'anonymous'}_{id(websocket)}"
        self._active_connections[connection_id] = (websocket, user_id)
        logger.info(f"WebSocket 连接建立: {connection_id}")

        try:
            session = await self._voice_service.start_session(user_id or "anonymous")
            await websocket.send_json(
                {
                    "type": "session_started",
                    "data": {"session_id": session.session_id},
                }
            )

            audio_reader = AudioStreamReader()

            async for audio_frame in audio_reader.read_websocket(websocket):
                if len(audio_frame) == 0:
                    break

                session = await self._voice_service.process_audio_frame(
                    session.session_id, audio_frame
                )

                if session and session.state.value == "awakened":
                    await websocket.send_json(
                        {
                            "type": "wake_word_detected",
                            "data": {
                                "keyword": session.wake_word,
                                "session_id": session.session_id,
                            },
                        }
                    )

        except WebSocketDisconnect:
            logger.info(f"WebSocket 断开: {connection_id}")
        except Exception as e:
            logger.error(f"WebSocket 错误: {e}")
            await websocket.send_json(
                {"type": "error", "data": {"message": str(e)}}
            )
        finally:
            if connection_id in self._active_connections:
                del self._active_connections[connection_id]


voice_handler: Optional[VoiceWebSocketHandler] = None


@router.websocket("/stream")
async def voice_stream(websocket: WebSocket, user_id: Optional[str] = None):
    global voice_handler
    if voice_handler is None:
        from src.voice.application.voice_activation_service import (
            get_voice_activation_service,
        )

        voice_service = get_voice_activation_service()
        voice_handler = VoiceWebSocketHandler(voice_service)

    await voice_handler.handle_connection(websocket, user_id)


@router.get("/sessions")
async def list_sessions(user_id: Optional[str] = None):
    from src.voice.application.voice_activation_service import (
        get_voice_activation_service,
    )

    voice_service = get_voice_activation_service()
    sessions = voice_service.list_sessions(user_id)

    return {
        "sessions": [
            {
                "session_id": s.session_id,
                "user_id": s.user_id,
                "state": s.state.value,
                "wake_word": s.wake_word,
                "duration": s.duration,
            }
            for s in sessions
        ]
    }


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    from src.voice.application.voice_activation_service import (
        get_voice_activation_service,
    )

    voice_service = get_voice_activation_service()
    session = voice_service.get_session(session_id)

    if not session:
        return {"error": "Session not found"}, 404

    return {
        "session_id": session.session_id,
        "user_id": session.user_id,
        "state": session.state.value,
        "wake_word": session.wake_word,
        "transcription": session.transcription,
        "duration": session.duration,
    }
