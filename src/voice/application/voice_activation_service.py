from datetime import datetime
from typing import AsyncGenerator, Optional
import numpy as np

from src.speech.application.wakeword_service import WakeWordService
from src.speech.domain.wakeword import WakeWordResult
from src.voice.domain.entities import VoiceSession, VoiceSessionState
from src._shared.utils.logger import get_logger

logger = get_logger(__name__)


class VoiceActivationService:
    def __init__(
        self,
        wake_word_service: WakeWordService,
        ws_manager: Optional["WebSocketManager"] = None,
    ):
        from src._infrastructure.websocket import WebSocketManager

        self._wake_word_service = wake_word_service
        self._ws_manager = ws_manager
        self._sessions: dict[str, VoiceSession] = {}
        logger.info("VoiceActivationService 初始化完成")

    async def start_session(self, user_id: str) -> VoiceSession:
        session = VoiceSession(user_id=user_id)
        self._sessions[session.session_id] = session
        logger.info(f"创建语音会话: {session.session_id}, 用户: {user_id}")
        return session

    async def process_audio_frame(
        self,
        session_id: str,
        audio_frame: np.ndarray,
    ) -> VoiceSession | None:
        session = self._sessions.get(session_id)
        if not session:
            logger.warning(f"会话不存在: {session_id}")
            return None

        if session.state == VoiceSessionState.LISTENING:
            wake_result = self._wake_word_service.detect(audio_frame)
            if wake_result:
                session.activate(wake_result.keyword)
                await self._notify_user(
                    session.user_id,
                    {
                        "type": "wake_word_detected",
                        "data": {
                            "keyword": wake_result.keyword,
                            "confidence": wake_result.confidence,
                            "session_id": session.session_id,
                        },
                    },
                )
                logger.info(
                    f"唤醒词检测成功: {wake_result.keyword}, 会话: {session_id}"
                )

        return session

    async def stream_listen(
        self,
        session_id: str,
        audio_generator: AsyncGenerator[np.ndarray, None],
    ) -> AsyncGenerator[WakeWordResult, None]:
        session = self._sessions.get(session_id)
        if not session:
            logger.warning(f"会话不存在: {session_id}")
            return

        session.state = VoiceSessionState.LISTENING
        logger.info(f"开始监听音频流: {session_id}")

        async for audio_frame in audio_generator:
            result = self._wake_word_service.detect(audio_frame)
            if result:
                session.activate(result.keyword)
                await self._notify_user(
                    session.user_id,
                    {"type": "wake_word_detected", "data": {"keyword": result.keyword}},
                )
                yield result
                break

    async def complete_session(
        self, session_id: str, transcription: str
    ) -> VoiceSession | None:
        session = self._sessions.get(session_id)
        if session:
            session.complete(transcription)
            logger.info(f"会话完成: {session_id}, 转写: {transcription[:50]}...")
        return session

    async def fail_session(self, session_id: str, error: str) -> VoiceSession | None:
        session = self._sessions.get(session_id)
        if session:
            session.fail(error)
            logger.error(f"会话失败: {session_id}, 错误: {error}")
        return session

    def get_session(self, session_id: str) -> VoiceSession | None:
        return self._sessions.get(session_id)

    def list_sessions(self, user_id: Optional[str] = None) -> list[VoiceSession]:
        if user_id:
            return [s for s in self._sessions.values() if s.user_id == user_id]
        return list(self._sessions.values())

    async def _notify_user(self, user_id: str, message: dict):
        if self._ws_manager:
            try:
                await self._ws_manager.broadcast_to_user(user_id, message)
            except Exception as e:
                logger.error(f"发送 WebSocket 消息失败: {e}")


voice_activation_service: VoiceActivationService | None = None


def get_voice_activation_service() -> VoiceActivationService:
    global voice_activation_service
    if voice_activation_service is None:
        from src.speech.application.wakeword_service import get_wake_word_service

        wake_word_service = get_wake_word_service()
        voice_activation_service = VoiceActivationService(wake_word_service)
    return voice_activation_service
