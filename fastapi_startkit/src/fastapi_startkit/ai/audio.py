"""Audio generation API — text-to-speech via a pluggable provider."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import uuid
from typing import Any

from .audio_factory import (
    AudioFactory,
    ElevenLabsAudioFactory,
    GoogleAudioFactory,
    OpenAIAudioFactory,
)
from .lab import Lab, LabConfig, ModelType

try:
    from fastapi_startkit.storage.storage import Storage
except Exception:  # pragma: no cover
    Storage = None  # type: ignore[assignment,misc]

try:
    from fastapi_startkit import Config
except Exception:  # pragma: no cover
    Config = None  # type: ignore[assignment,misc]

_AUDIO_FACTORIES: dict[Lab, Callable[[LabConfig], AudioFactory]] = {
    Lab.OPENAI: lambda cfg: OpenAIAudioFactory(api_key=cfg.api_key, base_url=cfg.url),
    Lab.OPENAI_COMPATIBLE: lambda cfg: OpenAIAudioFactory(api_key=cfg.api_key, base_url=cfg.url),
    Lab.GOOGLE: lambda cfg: GoogleAudioFactory(api_key=cfg.api_key),
    Lab.ELEVENLABS: lambda cfg: ElevenLabsAudioFactory(api_key=cfg.api_key),
}


class AudioResponse:
    """Returned by :meth:`Audio.generate`.

    Holds raw MP3 (or other format) bytes and provides async helpers to
    persist the audio to any configured storage disk::

        audio = await Audio.of("Hello world").generate()

        path = await audio.store()                     # auto-named, private disk
        path = await audio.storeAs("greeting.mp3")     # named, private disk
        path = await audio.storePublicly()             # auto-named, public disk
        path = await audio.storePubliclyAs("greeting.mp3")
    """

    def __init__(self, data: bytes, fmt: str = "mp3"):
        self._data = data
        self._fmt = fmt

    @property
    def data(self) -> bytes:
        """Raw audio bytes."""
        return self._data

    def _auto_filename(self) -> str:
        return f"{uuid.uuid4()}.{self._fmt}"

    async def store(self) -> str:
        """Save to the default private disk with an auto-generated filename."""
        return await self._save(self._auto_filename(), disk="local")

    async def storeAs(self, name: str) -> str:
        """Save to the default private disk with a custom filename."""
        return await self._save(name, disk="local")

    async def storePublicly(self) -> str:
        """Save to the public disk with an auto-generated filename."""
        return await self._save(self._auto_filename(), disk="public")

    async def storePubliclyAs(self, name: str) -> str:
        """Save to the public disk with a custom filename."""
        return await self._save(name, disk="public")

    async def _save(self, name: str, disk: str = "local") -> str:
        return await asyncio.to_thread(self._save_sync, name, disk)

    def _save_sync(self, name: str, disk: str) -> str:
        """Try the Storage facade first; fall back to a temp file."""
        if Storage is not None:
            try:
                Storage.disk(disk).put(name, self._data)
                return name
            except Exception:
                pass
        import os
        import tempfile

        path = os.path.join(tempfile.gettempdir(), name)
        with open(path, "wb") as f:
            f.write(self._data)
        return path


class Audio:
    """Fluent builder for text-to-speech generation.

    The active backend is selected from :attr:`~fastapi_startkit.ai.AIConfig.default_audio`
    (env: ``AI_AUDIO_PROVIDER``). Defaults to OpenAI TTS.

    Usage::

        audio = await Audio.of("Hello world").generate()
        audio = await Audio.of("Hello world").female().generate()
        audio = await Audio.of("Hello world").male().generate()
        audio = await Audio.of("Hello world").voice("nova").generate()

    Available OpenAI TTS voices: alloy, echo, fable, onyx, nova, shimmer.
    """

    _DEFAULT_VOICE = "alloy"
    _DEFAULT_FEMALE_VOICE = "nova"
    _DEFAULT_MALE_VOICE = "onyx"

    def __init__(self, text: str, config: Any = None):
        self._text = text
        self._voice: str = self._DEFAULT_VOICE
        self._model: str | None = None
        self._provider: str | None = None
        self._speed: float = 1.0
        self._response_format: str = "mp3"
        self._config: Any = config

    @classmethod
    def of(cls, text: str, config: Any = None) -> "Audio":
        """Create an :class:`Audio` builder with the given input text."""
        return cls(text, config=config)

    def female(self) -> "Audio":
        """Use a female voice (``nova``)."""
        self._voice = self._DEFAULT_FEMALE_VOICE
        return self

    def male(self) -> "Audio":
        """Use a male voice (``onyx``)."""
        self._voice = self._DEFAULT_MALE_VOICE
        return self

    def voice(self, name: str) -> "Audio":
        """Set an explicit TTS voice name.

        OpenAI voices: ``alloy``, ``echo``, ``fable``, ``onyx``, ``nova``,
        ``shimmer``.
        """
        self._voice = name
        return self

    def model(self, name: str) -> "Audio":
        """Override the TTS model (default: ``tts-1``).

        Use ``tts-1-hd`` for higher quality at the cost of latency.
        """
        self._model = name
        return self

    def provider(self, name: str) -> "Audio":
        self._provider = name
        return self

    def speed(self, value: float) -> "Audio":
        """Set speech speed (0.25 – 4.0, default: 1.0)."""
        self._speed = value
        return self

    def format(self, fmt: str) -> "Audio":
        """Set output format: ``mp3``, ``opus``, ``aac``, or ``flac``."""
        self._response_format = fmt
        return self

    async def generate(self) -> AudioResponse:
        """Call the configured TTS provider and return an :class:`AudioResponse`."""
        lab_config = self._get_lab_config()
        provider = self._resolve_provider(lab_config)
        data = await provider.synthesize(
            text=self._text,
            voice=self._voice,
            model=lab_config.model or "tts-1",
            speed=self._speed,
            fmt=self._response_format,
        )
        return AudioResponse(data=data, fmt=self._response_format)

    def _get_ai_config(self) -> Any:
        if self._config is not None:
            return self._config
        try:
            return Config.get("ai") if Config is not None else None  # type: ignore[union-attr]
        except Exception:
            return None

    def _get_lab_config(self) -> LabConfig:
        return Lab.get_config(
            model=self._model,
            provider=self._provider,
            type=ModelType.AUDIO,
            config=self._get_ai_config(),
        )

    def _resolve_provider_name(self) -> str:
        return self._get_lab_config().name

    def _resolve_model(self) -> str:
        return self._get_lab_config().model or "tts-1"

    def _resolve_provider(self, lab_config: LabConfig | None = None) -> AudioFactory:
        try:
            resolved = lab_config or self._get_lab_config()
        except ValueError as exc:
            raise ValueError(
                f"Unknown audio provider: {self._provider!r}. Use 'openai', 'google', 'elevenlabs', or 'openrouter'."
            ) from exc
        factory = _AUDIO_FACTORIES.get(resolved.driver)
        if factory is None:
            raise ValueError(
                f"Unknown audio provider: {resolved.name!r}. Use 'openai', 'google', 'elevenlabs', or 'openrouter'."
            )
        return factory(resolved)
