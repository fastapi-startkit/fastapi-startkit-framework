"""Audio synthesis provider abstractions.

Providers implement the :class:`AudioFactory` ABC so that the
:class:`~fastapi_startkit.ai.Audio` builder is not hard-wired to a single
vendor.  Select the active provider via ``AI_AUDIO_PROVIDER`` in your
``.env`` (or ``AIConfig.default_audio``).

Supported providers
-------------------
* ``openai``     — OpenAI TTS (tts-1 / tts-1-hd) (default)
* ``google``     — Google Gemini TTS via the ``google-genai`` SDK
* ``elevenlabs`` — ElevenLabs TTS via the ``elevenlabs`` SDK
"""

from __future__ import annotations

import asyncio
import io
import struct
import wave
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import override


@dataclass(frozen=True)
class ConversationLine:
    speaker: str
    text: str
    style: str | None = None


# Provider SDKs are optional extras imported lazily per backend, so they are
# absent from the type-check environment; the pyright ignores below cover only that.


class AudioFactory(ABC):
    """Abstract base for text-to-speech backends."""

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        voice: str | None,
        model: str,
        speed: float,
        fmt: str,
        language: str | None = None,
        instructions: str | None = None,
    ) -> bytes:
        """Convert *text* to speech and return raw audio bytes."""

    async def synthesize_conversation(
        self,
        speakers: Mapping[str, str],
        lines: Sequence[ConversationLine],
        model: str,
        speed: float,
        fmt: str,
        language: str | None = None,
        instructions: str | None = None,
    ) -> bytes:
        raise NotImplementedError(f"{type(self).__name__} does not support multi-speaker audio conversations.")


class OpenAIAudioFactory(AudioFactory):
    """OpenAI TTS provider using :class:`openai.AsyncOpenAI`.

    Supported voices: ``alloy``, ``echo``, ``fable``, ``onyx``, ``nova``,
    ``shimmer``.  Supported formats: ``mp3``, ``opus``, ``aac``, ``flac``.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        default_voice: str | None = "alloy",
    ):
        self._api_key = api_key
        self._base_url = base_url
        self._default_voice = default_voice

    async def synthesize(
        self,
        text: str,
        voice: str | None,
        model: str,
        speed: float,
        fmt: str,
        language: str | None = None,
        instructions: str | None = None,
    ) -> bytes:
        import openai  # noqa: PLC0415  # type: ignore[import-not-found]

        client = openai.AsyncOpenAI(api_key=self._api_key, base_url=self._base_url)
        selected_voice = voice if voice is not None else self._default_voice
        voice_param = (
            selected_voice
            if selected_voice is not None
            else getattr(openai, "omit", getattr(openai, "NOT_GIVEN", None))
        )
        request_kwargs: dict[str, object] = {
            "model": model,
            "voice": voice_param,
            "input": text,
            "speed": speed,
            "response_format": fmt,
        }
        if instructions:
            request_kwargs["instructions"] = instructions
        response = await client.audio.speech.create(**request_kwargs)
        return response.read()


class GoogleAudioFactory(AudioFactory):
    """Google Gemini TTS provider via the ``google-genai`` SDK.

    Requires: ``pip install google-genai``

    Configure via ``.env``::

        AI_AUDIO_PROVIDER=google
        GEMINI_API_KEY=your-key        # or GOOGLE_API_KEY

    Default model: ``gemini-2.5-flash-preview-tts``.

    Google voice names (pass via :meth:`~fastapi_startkit.ai.Audio.voice`):
    ``Kore``, ``Aoede``, ``Puck``, ``Charon``, ``Fenrir``, ``Leda``,
    ``Orus``, ``Zephyr``.

    OpenAI-compatible voice aliases are also accepted and mapped
    automatically:

    +----------+-------------+
    | Alias    | Google voice|
    +==========+=============+
    | nova     | Aoede       |
    | alloy    | Kore        |
    | echo     | Charon      |
    | fable    | Puck        |
    | onyx     | Fenrir      |
    | shimmer  | Leda        |
    +----------+-------------+

    The provider returns **WAV** bytes regardless of the requested format,
    because Gemini TTS yields raw PCM16 which is wrapped in a WAV container.
    """

    _VOICE_MAP: dict[str, str] = {
        "nova": "Aoede",
        "alloy": "Kore",
        "echo": "Charon",
        "fable": "Puck",
        "onyx": "Fenrir",
        "shimmer": "Leda",
    }

    def __init__(self, api_key: str | None = None):
        self._api_key = api_key

    async def synthesize(
        self,
        text: str,
        voice: str | None,
        model: str,
        speed: float,
        fmt: str,
        language: str | None = None,
        instructions: str | None = None,
    ) -> bytes:
        from google import genai  # noqa: PLC0415  # pyright: ignore[reportAttributeAccessIssue]
        from google.genai import types  # noqa: PLC0415  # pyright: ignore[reportMissingImports]

        client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(api_version="v1beta"),
        )
        selected_voice = voice or "alloy"
        google_voice = self._VOICE_MAP.get(selected_voice, selected_voice)

        speech_kwargs: dict[str, object] = {
            "voice_config": types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(
                    voice_name=google_voice,
                )
            )
        }
        if language:
            speech_kwargs["language_code"] = language

        contents: object = text
        if instructions:
            if self._uses_speech_metadata(model):
                contents = [
                    types.Content(
                        role="user",
                        parts=[
                            types.Part(
                                text=text,
                                speech_metadata=types.SpeechMetadata(style=instructions),
                            )
                        ],
                    )
                ]
            else:
                contents = f"{instructions}\n\n{text}"

        async with client.aio as aclient:
            response = await aclient.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(**speech_kwargs),
                ),
            )

        return self._extract_audio(response, model, fmt)

    @override
    async def synthesize_conversation(
        self,
        speakers: Mapping[str, str],
        lines: Sequence[ConversationLine],
        model: str,
        speed: float,
        fmt: str,
        language: str | None = None,
        instructions: str | None = None,
    ) -> bytes:
        from google import genai  # noqa: PLC0415  # pyright: ignore[reportAttributeAccessIssue]
        from google.genai import types  # noqa: PLC0415  # pyright: ignore[reportMissingImports]

        client = genai.Client(
            api_key=self._api_key,
            http_options=types.HttpOptions(api_version="v1beta"),
        )

        speech_kwargs: dict[str, object] = {}
        if language:
            speech_kwargs["language_code"] = language

        if len(speakers) == 1:
            sole_voice = next(iter(speakers.values()))
            google_voice = self._VOICE_MAP.get(sole_voice, sole_voice)
            speech_kwargs["voice_config"] = types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=google_voice)
            )
        else:
            speaker_voice_configs = [
                types.SpeakerVoiceConfig(
                    speaker=name,
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(
                            voice_name=self._VOICE_MAP.get(voice, voice),
                        )
                    ),
                )
                for name, voice in speakers.items()
            ]
            speech_kwargs["multi_speaker_voice_config"] = types.MultiSpeakerVoiceConfig(
                speaker_voice_configs=speaker_voice_configs
            )

        contents = (
            self._build_speech_metadata_contents(types, lines, instructions)
            if self._uses_speech_metadata(model)
            else self._build_transcript_prompt(lines, instructions)
        )

        async with client.aio as aclient:
            response = await aclient.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(**speech_kwargs),
                ),
            )

        return self._extract_audio(response, model, fmt)

    @staticmethod
    def _extract_audio(response: object, model: str, fmt: str) -> bytes:
        candidates = getattr(response, "candidates", None) or []
        content = candidates[0].content if candidates else None
        parts = content.parts if content and content.parts else []
        raw_data = next(
            (part.inline_data.data for part in parts if part.inline_data and part.inline_data.data),
            None,
        )
        if not raw_data:
            raise RuntimeError(f"Google TTS model {model!r} returned no audio data.")
        is_wav = raw_data[:4] == b"RIFF" and raw_data[8:12] == b"WAVE"
        if fmt.lower() == "pcm":
            return _wav_to_pcm(raw_data) if is_wav else raw_data
        return raw_data if is_wav else _pcm_to_wav(raw_data)

    @staticmethod
    def _uses_speech_metadata(model: str) -> bool:
        return not model.startswith("gemini-2.")

    @staticmethod
    def _build_speech_metadata_contents(
        types: object,
        lines: Sequence[ConversationLine],
        instructions: str | None,
    ) -> list[object]:
        parts = []
        for line in lines:
            style = GoogleAudioFactory._combine_style(instructions, line.style)
            metadata_kwargs: dict[str, str] = {"speaker": line.speaker}
            if style:
                metadata_kwargs["style"] = style
            parts.append(
                types.Part(  # type: ignore[attr-defined]
                    text=line.text,
                    speech_metadata=types.SpeechMetadata(**metadata_kwargs),  # type: ignore[attr-defined]
                )
            )
        return [types.Content(role="user", parts=parts)]  # type: ignore[attr-defined]

    @staticmethod
    def _combine_style(instructions: str | None, style: str | None) -> str | None:
        if instructions and style:
            return f"{instructions} Tone: {style}"
        return instructions or style

    @staticmethod
    def _build_transcript_prompt(
        lines: Sequence[ConversationLine],
        instructions: str | None,
    ) -> str:
        script_lines = [
            f"{line.speaker} ({line.style}): {line.text}" if line.style else f"{line.speaker}: {line.text}"
            for line in lines
        ]
        script = "\n".join(script_lines)
        return f"{instructions}\n\n{script}" if instructions else script


class ElevenLabsAudioFactory(AudioFactory):
    """ElevenLabs TTS provider via the ``elevenlabs`` SDK.

    Requires: ``pip install elevenlabs``

    Configure via ``.env``::

        AI_AUDIO_PROVIDER=elevenlabs
        ELEVENLABS_API_KEY=your-key

    Voice names are mapped to ElevenLabs voice IDs.  You can pass any
    ElevenLabs voice ID directly via :meth:`~fastapi_startkit.ai.Audio.voice`,
    or use one of the built-in aliases:

    +----------+----------------+---------+
    | Alias    | EL Name        | Gender  |
    +==========+================+=========+
    | nova     | Rachel         | female  |
    | alloy    | Bella          | female  |
    | shimmer  | Elli           | female  |
    | onyx     | Adam           | male    |
    | echo     | Antoni         | male    |
    | fable    | Arnold         | male    |
    +----------+----------------+---------+

    Default model: ``eleven_multilingual_v2``.
    Override with :meth:`~fastapi_startkit.ai.Audio.model`.

    .. note::
        The ``speed`` parameter is accepted for API compatibility but is
        not currently supported by ElevenLabs.
    """

    _VOICE_MAP: dict[str, str] = {
        "nova": "21m00Tcm4TlvDq8ikWAM",
        "alloy": "EXAVITQu4vr4xnSDxMaL",
        "shimmer": "MF3mGyEYCl7XYWbV9V6O",
        "onyx": "pNInz6obpgDQGcFmaJgB",
        "echo": "ErXwobaYiN019PkySvjV",
        "fable": "VR6AewLTigWG4xSOukaG",
    }
    _OUTPUT_FORMAT_MAP: dict[str, str] = {
        "mp3": "mp3_44100_128",
        "pcm": "pcm_24000",
        "opus": "opus_48000_128",
    }

    def __init__(self, api_key: str | None = None):
        self._api_key = api_key

    async def synthesize(
        self,
        text: str,
        voice: str | None,
        model: str,
        speed: float,
        fmt: str,
        language: str | None = None,
        instructions: str | None = None,
    ) -> bytes:
        from elevenlabs.client import ElevenLabs  # noqa: PLC0415  # pyright: ignore[reportMissingImports]

        selected_voice = voice or "alloy"
        voice_id = self._VOICE_MAP.get(selected_voice, selected_voice)
        client = ElevenLabs(api_key=self._api_key)

        audio_chunks = await asyncio.to_thread(
            client.text_to_speech.convert,
            voice_id=voice_id,
            text=text,
            model_id=model,
            output_format=self._OUTPUT_FORMAT_MAP.get(fmt.lower(), "mp3_44100_128"),
        )
        return b"".join(audio_chunks)


def _pcm_to_wav(
    pcm_data: bytes,
    sample_rate: int = 24000,
    channels: int = 1,
    bit_depth: int = 16,
) -> bytes:
    """Wrap raw PCM16 samples in a minimal RIFF/WAV container.

    Gemini TTS returns signed 16-bit little-endian PCM at 24 kHz mono.
    Most audio players and APIs accept WAV, so we wrap it here.
    """
    data_size = len(pcm_data)
    byte_rate = sample_rate * channels * bit_depth // 8
    block_align = channels * bit_depth // 8

    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bit_depth,
        b"data",
        data_size,
    )
    return header + pcm_data


def _wav_to_pcm(wav_data: bytes) -> bytes:
    with wave.open(io.BytesIO(wav_data), "rb") as wav_file:
        return wav_file.readframes(wav_file.getnframes())
