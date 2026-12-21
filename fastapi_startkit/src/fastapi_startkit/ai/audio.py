"""Audio generation API — text-to-speech via a pluggable provider."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Optional

from dotty_dict import Dotty

if TYPE_CHECKING:
    from .audio_factory import AudioFactory

try:
    from fastapi_startkit.storage.storage import Storage
except Exception:  # pragma: no cover
    Storage = None  # type: ignore[assignment,misc]

try:
    from fastapi_startkit import Config
except Exception:  # pragma: no cover
    Config = None  # type: ignore[assignment,misc]


def _read(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, (Mapping, Dotty)):
        return obj.get(key, default)
    return getattr(obj, key, default)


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
        provider = self._resolve_provider()
        data = await provider.synthesize(
            text=self._text,
            voice=self._voice,
            model=self._resolve_model(),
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

    def _resolve_provider_name(self, ai_config: Any = None) -> str:
        if self._provider:
            return self._provider
        if ai_config is None:
            ai_config = self._get_ai_config()
        for attr in ("default_for_audio", "default_audio", "default"):
            value = _read(ai_config, attr)
            if isinstance(value, str) and value:
                return value
        return "openai"

    @staticmethod
    def _configured_default_audio_model(ai_config: Any, provider_name: str) -> str | None:
        providers = _read(ai_config, "providers")
        provider_cfg = _read(providers, provider_name)
        models = _read(provider_cfg, "models")
        default_model = _read(models, "default_audio")
        if isinstance(default_model, str) and default_model:
            return default_model
        return None

    def _resolve_model(self) -> str:
        if self._model:
            return self._model
        ai_config = self._get_ai_config()
        provider_name = self._resolve_provider_name(ai_config)
        default_model = self._configured_default_audio_model(ai_config, provider_name)
        if default_model:
            return default_model
        normalized = "google" if provider_name == "gemini" else provider_name
        if normalized != provider_name:
            aliased_model = self._configured_default_audio_model(ai_config, normalized)
            if aliased_model:
                return aliased_model
        from .config.ai import AIConfig  # noqa: PLC0415

        fallback_model = self._configured_default_audio_model(AIConfig(), normalized)
        if fallback_model:
            return fallback_model
        return "tts-1"

    def _resolve_provider(self) -> "AudioFactory":
        from .audio_factory import (  # noqa: PLC0415
            ElevenLabsAudioFactory,
            GoogleAudioFactory,
            OpenAIAudioFactory,
        )

        ai_config = self._get_ai_config()
        provider_name = self._resolve_provider_name(ai_config)
        api_key: Optional[str] = None
        base_url: Optional[str] = None
        google_key: Optional[str] = None
        elevenlabs_key: Optional[str] = None
        openrouter_key: Optional[str] = None
        openrouter_url: Optional[str] = None

        providers = _read(ai_config, "providers")
        openai_cfg = _read(providers, "openai")
        if openai_cfg is not None:
            api_key = _read(openai_cfg, "key") or None
            base_url = _read(openai_cfg, "url") or None
        google_cfg = _read(providers, "google")
        if google_cfg is not None:
            google_key = _read(google_cfg, "key") or None
        el_cfg = _read(providers, "elevenlabs")
        if el_cfg is not None:
            elevenlabs_key = _read(el_cfg, "key") or None
        openrouter_cfg = _read(providers, "openrouter")
        if openrouter_cfg is not None:
            openrouter_key = _read(openrouter_cfg, "key") or None
            openrouter_url = _read(openrouter_cfg, "url") or None

        if provider_name == "openai":
            return OpenAIAudioFactory(api_key=api_key, base_url=base_url)
        if provider_name in ("google", "gemini"):
            if provider_name == "gemini":
                gemini_cfg = _read(providers, "gemini")
                if gemini_cfg is not None:
                    google_key = _read(gemini_cfg, "key") or google_key
            if google_key is None:
                from .config.config import GoogleConfig  # noqa: PLC0415

                google_key = GoogleConfig().key or None
            return GoogleAudioFactory(api_key=google_key)
        if provider_name == "elevenlabs":
            return ElevenLabsAudioFactory(api_key=elevenlabs_key)
        if provider_name == "openrouter":
            if openrouter_key is None or openrouter_url is None:
                from .config.config import OpenRouterConfig  # noqa: PLC0415

                defaults = OpenRouterConfig()
                if openrouter_key is None:
                    openrouter_key = defaults.key or None
                if openrouter_url is None:
                    openrouter_url = defaults.url or None
            return OpenAIAudioFactory(api_key=openrouter_key, base_url=openrouter_url)

        provider_cfg = _read(providers, provider_name)
        driver = _read(provider_cfg, "driver")
        if isinstance(driver, str) and driver:
            cfg_key = _read(provider_cfg, "key") or None
            cfg_url = _read(provider_cfg, "url") or None
            if driver in ("openai", "openai-compatible"):
                return OpenAIAudioFactory(api_key=cfg_key, base_url=cfg_url)
            if driver == "google":
                return GoogleAudioFactory(api_key=cfg_key)
            if driver == "elevenlabs":
                return ElevenLabsAudioFactory(api_key=cfg_key)

        raise ValueError(
            f"Unknown audio provider: {provider_name!r}. Use 'openai', 'google', 'elevenlabs', or 'openrouter'."
        )
