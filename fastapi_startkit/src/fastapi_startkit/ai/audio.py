"""Audio generation API — text-to-speech via a pluggable provider."""

from __future__ import annotations

import asyncio
import uuid

from .audio_factory import AudioFactory, ConversationLine
from .lab import LabConfig, ModelType

try:
    from fastapi_startkit.storage.storage import Storage
except Exception:  # pragma: no cover
    Storage = None  # type: ignore[assignment,misc]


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

    def __init__(self, text: str):
        self._text = text
        self._voice: str | None = None
        self._model: str | None = None
        self._provider: str | None = None
        self._language: str | None = None
        self._instructions: str | None = None
        self._speed: float = 1.0
        self._response_format: str = "mp3"

    @classmethod
    def of(cls, text: str) -> "Audio":
        """Create an :class:`Audio` builder with the given input text."""
        return cls(text)

    @classmethod
    def conversation(cls) -> AudioConversation:
        return AudioConversation()

    def female(self) -> "Audio":
        """Use a female voice (``nova``)."""
        self._voice = self._DEFAULT_FEMALE_VOICE
        return self

    def male(self) -> "Audio":
        """Use a male voice (``onyx``)."""
        self._voice = self._DEFAULT_MALE_VOICE
        return self

    def voice(self, name: str | None) -> "Audio":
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

    def language(self, code: str) -> "Audio":
        self._language = code
        return self

    def instructions(self, text: str) -> "Audio":
        self._instructions = text
        return self

    def speed(self, value: float) -> "Audio":
        """Set speech speed (0.25 – 4.0, default: 1.0)."""
        self._speed = value
        return self

    def response_format(self, fmt: str) -> "Audio":
        if not fmt or not fmt.strip():
            raise ValueError("Audio response format must be a non-empty string.")
        self._response_format = fmt.strip().lower()
        return self

    def format(self, fmt: str) -> "Audio":
        return self.response_format(fmt)

    async def generate(self) -> AudioResponse:
        """Call the configured TTS provider and return an :class:`AudioResponse`."""
        lab_config = LabConfig.resolve(self._provider, ModelType.AUDIO)
        provider = self._resolve_provider(lab_config)
        model = lab_config.get_model(self._model, ModelType.AUDIO)
        if self._language is None and self._instructions is None:
            data = await provider.synthesize(
                text=self._text,
                voice=self._voice,
                model=model,
                speed=self._speed,
                fmt=self._response_format,
            )
        else:
            data = await provider.synthesize(
                text=self._text,
                voice=self._voice,
                model=model,
                speed=self._speed,
                fmt=self._response_format,
                language=self._language,
                instructions=self._instructions,
            )
        return AudioResponse(data=data, fmt=self._response_format)

    def _resolve_provider(self, lab_config: LabConfig | None = None) -> AudioFactory:
        lab_config = lab_config or LabConfig.resolve(self._provider, ModelType.AUDIO)
        return lab_config.driver.get_audio_factory(lab_config)


class AudioConversation:
    def __init__(self) -> None:
        self._model: str | None = None
        self._provider: str | None = None
        self._language: str | None = None
        self._instructions: str | None = None
        self._speed: float = 1.0
        self._response_format: str = "mp3"
        self._speakers: dict[str, str] = {}
        self._lines: list[ConversationLine] = []

    def model(self, name: str) -> AudioConversation:
        self._model = name
        return self

    def provider(self, name: str) -> AudioConversation:
        self._provider = name
        return self

    def language(self, code: str) -> AudioConversation:
        self._language = code
        return self

    def instructions(self, text: str) -> AudioConversation:
        self._instructions = text
        return self

    def speaker(self, name: str, voice: str) -> AudioConversation:
        if not name or not name.strip():
            raise ValueError("Speaker name must be a non-empty string.")
        if not voice or not voice.strip():
            raise ValueError("Speaker voice must be a non-empty string.")
        if name in self._speakers:
            raise ValueError(f"Speaker {name!r} is already registered.")
        self._speakers[name] = voice
        return self

    def say(self, speaker: str, text: str, style: str | None = None) -> AudioConversation:
        if not speaker or not speaker.strip():
            raise ValueError("Speaker name must be a non-empty string.")
        if not text or not text.strip():
            raise ValueError("Conversation line text must be a non-empty string.")
        self._lines.append(ConversationLine(speaker=speaker, text=text, style=style))
        return self

    def speed(self, value: float) -> AudioConversation:
        self._speed = value
        return self

    def response_format(self, fmt: str) -> AudioConversation:
        if not fmt or not fmt.strip():
            raise ValueError("Audio response format must be a non-empty string.")
        self._response_format = fmt.strip().lower()
        return self

    def format(self, fmt: str) -> AudioConversation:
        return self.response_format(fmt)

    async def generate(self) -> AudioResponse:
        if not self._lines:
            raise ValueError("Audio conversation requires at least one line.")
        for line in self._lines:
            if line.speaker not in self._speakers:
                raise ValueError(f"Unknown speaker {line.speaker!r}. Register it with .speaker() first.")

        lab_config = LabConfig.resolve(self._provider, ModelType.AUDIO)
        provider = self._resolve_provider(lab_config)
        data = await provider.synthesize_conversation(
            speakers=dict(self._speakers),
            lines=list(self._lines),
            model=lab_config.get_model(self._model, ModelType.AUDIO),
            speed=self._speed,
            fmt=self._response_format,
            language=self._language,
            instructions=self._instructions,
        )
        return AudioResponse(data=data, fmt=self._response_format)

    def _resolve_provider(self, lab_config: LabConfig | None = None) -> AudioFactory:
        lab_config = lab_config or LabConfig.resolve(self._provider, ModelType.AUDIO)
        return lab_config.driver.get_audio_factory(lab_config)
