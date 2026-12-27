# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Load the desktop's full transcription model only when it is first needed.

Wake recognition still uses its separate, eager tiny model. This wrapper keeps
the full model resident after first use and never unloads an active model.
"""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

log = logging.getLogger('ultron.desktop')


class DeferredWhisperModel:
    """Thread-safe initialization preserving Whisper's transcribe arguments/result.

    Only loading is serialized; the resolved model keeps its existing inference
    concurrency. A failed initialization leaves the model unresolved so a later
    transcription may retry. ``status`` never resolves or validates weights.
    """

    def __init__(self, factory: Callable[[], Any], *, model_name: str) -> None:
        self._factory = factory
        self._model_name = model_name
        self._model: Any = None
        self._lock = threading.Lock()
        self._error_type: str | None = None

    def status(self) -> dict[str, object]:
        loaded = self._model is not None
        return {
            'model': self._model_name,
            'loaded': loaded,
            'deferred': not loaded,
            'loading': self._lock.locked(),
            'last_error_type': self._error_type,
        }

    def _resolve(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    try:
                        model = self._factory()
                        if model is None:
                            raise RuntimeError('Desktop STT model factory returned no model')
                    except Exception as error:
                        self._error_type = type(error).__name__
                        log.warning('Desktop full STT initialization failed (%s); a later request may retry',
                                    self._error_type)
                        raise
                    self._model = model
                    self._error_type = None
                    log.info('Desktop full STT model loaded on first transcription: %s', self._model_name)
        return self._model

    def transcribe(self, *args, **kwargs):
        return self._resolve().transcribe(*args, **kwargs)
