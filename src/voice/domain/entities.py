from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from uuid import uuid4


class VoiceSessionState(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    AWAKENED = "awakened"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class VoiceSession:
    session_id: str = field(default_factory=lambda: str(uuid4()))
    user_id: str = ""
    state: VoiceSessionState = VoiceSessionState.IDLE
    wake_word: str = ""
    start_time: datetime = field(default_factory=datetime.now)
    end_time: datetime = None
    transcription: str = ""
    audio_data: bytes = b""
    error_message: str = ""

    def activate(self, wake_word: str):
        self.state = VoiceSessionState.AWAKENED
        self.wake_word = wake_word

    def start_processing(self):
        self.state = VoiceSessionState.PROCESSING

    def complete(self, transcription: str):
        self.state = VoiceSessionState.COMPLETED
        self.transcription = transcription
        self.end_time = datetime.now()

    def fail(self, error_message: str):
        self.state = VoiceSessionState.ERROR
        self.error_message = error_message
        self.end_time = datetime.now()

    @property
    def duration(self) -> float:
        if self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return (datetime.now() - self.start_time).total_seconds()
