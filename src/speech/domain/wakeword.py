from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class WakeWordResult:
    keyword: str
    confidence: float
    timestamp: datetime

    def __post_init__(self):
        if not self.keyword:
            raise ValueError("唤醒词不能为空")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"置信度必须在 0.0~1.0 之间: {self.confidence}")
