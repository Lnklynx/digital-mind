from dataclasses import dataclass
from typing import Callable
import numpy as np


@dataclass
class OpenWakeWordConfig:
    wakeword_models: list[str] = None
    vad_threshold: float = 0.0
    enable_speex_noise_suppression: bool = False
    inference_framework: str = "onnx"


class OpenWakeWordAdapter:
    def __init__(self, config: OpenWakeWordConfig):
        self._model = None
        self._config = config

    def _ensure_model_loaded(self):
        if self._model is None:
            import openwakeword
            from openwakeword.model import Model

            openwakeword.utils.download_models()

            self._model = Model(
                wakeword_models=self._config.wakeword_models,
                vad_threshold=self._config.vad_threshold,
                enable_speex_noise_suppression=self._config.enable_speex_noise_suppression,
                inference_framework=self._config.inference_framework,
            )

    def predict(self, audio_frame: np.ndarray) -> dict[str, float]:
        self._ensure_model_loaded()
        return self._model.predict(audio_frame)

    def predict_clip(self, audio_path: str) -> dict[str, float]:
        self._ensure_model_loaded()
        return self._model.predict_clip(audio_path)

    def get_predictions(self, audio_frame: np.ndarray, threshold: float = 0.5) -> list[str]:
        predictions = self.predict(audio_frame)
        return [kw for kw, score in predictions.items() if score > threshold]

    def is_wake_word_detected(self, audio_frame: np.ndarray, threshold: float = 0.5) -> bool:
        predictions = self.predict(audio_frame)
        return any(score > threshold for score in predictions.values())

    def close(self):
        if self._model is not None:
            self._model = None
