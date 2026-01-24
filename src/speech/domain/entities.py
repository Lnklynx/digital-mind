from dataclasses import dataclass


@dataclass
class TranscriptionResult:
    text: str
    duration: float
    language: str
