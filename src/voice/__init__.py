"""Voice 模块 - 语音激活流程

职责：语音激活业务流程（唤醒词检测 → 收音 → ASR → Agent 触发）

定位：业务流程层，协调唤醒词检测和 Agent 执行

架构：
- domain/: 领域层（VoiceSession）
- application/: 应用层（VoiceActivationService）
- infrastructure/: 基础设施层（音频流处理）
- api/: API 层（WebSocket 接口）
"""

from src.voice.application.voice_activation_service import VoiceActivationService

__all__ = ["VoiceActivationService"]
