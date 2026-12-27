# Modified for Jarvis PT-BR, derived from Open Ultron. See NOTICE.
"""Opt-in deferred STT resolution without changing the speech API protocol."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Optional

from ultron.speech._stubs import SpeechBackend, TranscriptionResult


class DeferredSpeechBackend(SpeechBackend):
    """Resolve and validate a real backend on the first transcription only.

    Before that first request, health means that the required packages are
    installed, not that model files have been loaded or validated. The extra
    health_details() fields make this distinction explicit to API callers.
    """

    def __init__(
        self,
        factory: Callable[[], Optional[SpeechBackend]],
        dependency_available: Callable[[], bool],
        *,
        candidate_id: str = "faster-whisper",
    ) -> None:
        self._factory = factory
        self._dependency_available = dependency_available
        self._candidate_id = candidate_id
        self._backend: Optional[SpeechBackend] = None
        self._load_lock = threading.Lock()
        self._last_error: Optional[str] = None

    @property
    def backend_id(self) -> str:
        backend = self._backend
        return backend.backend_id if backend is not None else self._candidate_id

    def _resolve(self) -> SpeechBackend:
        if self._backend is None:
            with self._load_lock:
                if self._backend is None:
                    try:
                        backend = self._factory()
                        if backend is None:
                            raise RuntimeError("No healthy speech backend is available")
                        self._backend = backend
                        self._last_error = None
                    except Exception as exc:
                        self._last_error = str(exc)
                        raise
        assert self._backend is not None
        return self._backend

    def transcribe(
        self,
        audio: bytes,
        *,
        format: str = "wav",
        language: Optional[str] = None,
    ) -> TranscriptionResult:
        # Only initialization is serialized; initialized backends retain their
        # existing concurrency and transcription behavior.
        backend = self._resolve()
        return backend.transcribe(audio, format=format, language=language)

    def health(self) -> bool:
        backend = self._backend
        if backend is not None:
            return backend.health()
        return self._last_error is None and self._dependency_available()

    def health_details(self) -> dict[str, object]:
        loaded = self._backend is not None
        return {
            "loaded": loaded,
            "deferred": not loaded,
            "loading": self._load_lock.locked(),
            "availability_basis": "backend_health" if loaded else "installed_dependencies",
        }

    def last_error(self) -> Optional[str]:
        if self._last_error:
            return self._last_error
        last_error = getattr(self._backend, "last_error", None)
        return last_error() if callable(last_error) else None

    def supported_formats(self) -> list[str]:
        backend = self._backend
        if backend is not None:
            return backend.supported_formats()
        # Same advertised formats as the initial Faster-Whisper candidate.
        return ["wav", "mp3", "m4a", "ogg", "flac", "webm"]
