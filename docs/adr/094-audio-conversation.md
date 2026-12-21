# 094 — Multi-speaker audio conversations (`Audio.conversation()`)

**Date:** 2026-12-21
**Status:** Accepted

## Problem

`Audio.of(text)` synthesizes a single-speaker utterance with one voice. Generating multi-speaker dialogues (such as language-learning conversations or podcast segments) requires speaker-to-voice mapping, per-line speaker attribution, optional per-line style/tone cues, language hints, and overall conversation instructions. Callers had to drop down to vendor SDKs directly, losing provider configuration, `LabConfig` resolution, and `AudioResponse.store()`.

## Alternatives Considered

1. **Extend `Audio` with `.speaker()` / `.say()` methods on the same class** — mixes single-utterance (`Audio.of(text)`) and multi-speaker state on one object, allowing nonsensical combinations like `Audio.of("hi").speaker("alice", "Kore")`.
2. **Client-side line-by-line synthesis and audio concatenation for OpenAI / ElevenLabs** — loses cross-turn conversational prosody and pacing, and would require adding an audio transcoding/muxing dependency for MP3/Opus/AAC/FLAC streams.
3. **Separate `AudioConversation` builder returned by `Audio.conversation()` with a concrete `AudioFactory.synthesize_conversation()` hook** — keeps `Audio.of(...)` unchanged, gives multi-speaker dialogues a dedicated fluent API, and lets each `AudioFactory` opt in to native multi-speaker synthesis.

## Decision

Adopt alternative 3:

- Add `ConversationLine(speaker, text, style=None)` and `AudioConversation` in `fastapi_startkit.ai.audio`, constructed via `Audio.conversation()`.
- Support `.model()`, `.provider()`, `.language()`, `.instructions()`, `.speaker(name, voice)`, `.say(speaker, text, style=None)`, `.speed()`, `.response_format()` (with `.format()` as an alias, supporting `"mp3"`, `"wav"`, `"pcm"`, `"opus"`, `"aac"`, `"flac"`), and `await .generate() -> AudioResponse`.
- Add `.language(code)`, `.instructions(text)`, and `.response_format(fmt)` to single-speaker `Audio` as well, forwarding `language` and `instructions` to `AudioFactory.synthesize(...)` (Google uses `SpeechConfig.language_code` + `SpeechMetadata(style=instructions)` on Gemini 3+ or prompt prefix on Gemini 2.5 and returns raw PCM16 when `fmt == "pcm"` instead of wrapping in WAV; OpenAI forwards `instructions` and `response_format` directly; ElevenLabs maps `"pcm"`/`"opus"`/`"mp3"` to its `output_format` values).
- Validate inputs cleanly: non-empty unique speaker name and non-empty voice in `.speaker()`, non-empty speaker and text in `.say()`, and in `.generate()` require at least one line and verify every spoken line references a registered speaker.
- Add a non-abstract `AudioFactory.synthesize_conversation(...)` method that raises `NotImplementedError` by default. Existing custom factories keep working without modification, and providers without a native single-request multi-speaker TTS endpoint (`OpenAIAudioFactory`, `ElevenLabsAudioFactory`) fail explicitly with `NotImplementedError`.
- Implement `GoogleAudioFactory.synthesize()` and `synthesize_conversation()` using the `google-genai` native async client (`async with client.aio as aclient: await aclient.models.generate_content(...)`) on `v1beta` (`http_options=types.HttpOptions(api_version="v1beta")` is required because `google-genai` 3.x defaults to `v1`, where `speechConfig` is rejected with `400 INVALID_ARGUMENT` and TTS models are unavailable):
  - Maps each speaker voice through `_VOICE_MAP` (supporting both native Google voice names such as `Kore`/`Puck` and OpenAI aliases such as `nova`/`onyx`).
  - Passes `SpeechConfig(language_code=language, multi_speaker_voice_config=MultiSpeakerVoiceConfig(...))` for 2+ speakers (or `voice_config` for a single-speaker conversation).
  - Gemini 3+ TTS models (e.g. `gemini-3.8-flash-tts`) require `Part.speech_metadata = SpeechMetadata(speaker=..., style=...)` per text part and reject `system_instruction`, so conversation `instructions` are combined with per-line `style` in `SpeechMetadata.style`.
  - Gemini 2.5 TTS models (e.g. `gemini-2.5-flash-preview-tts`) reject `Part.speech_metadata`, so they receive a formatted transcript string (`instructions`, followed by `speaker (style): text` lines).

## Implementation Details

- `fastapi_startkit/src/fastapi_startkit/ai/audio.py`: `ConversationLine`, `AudioConversation`, and `Audio.conversation()`.
- `fastapi_startkit/src/fastapi_startkit/ai/audio_factory.py`: `AudioFactory.synthesize_conversation()` default raising `NotImplementedError`, and `GoogleAudioFactory.synthesize_conversation()`.
- `fastapi_startkit/src/fastapi_startkit/ai/__init__.py`: re-export `AudioConversation` and `ConversationLine`.

## Validation Plan

- `unittest`-style unit tests in `fastapi_startkit/tests/ai/test_audio.py` covering fluent builder validation, provider dispatch, `NotImplementedError` on OpenAI/ElevenLabs, `GoogleAudioFactory.synthesize_conversation()` for both Gemini 3+ (`SpeechMetadata`) and Gemini 2.5 (transcript) models, voice alias mapping, language code, instructions/style formatting, and `AudioResponse.store()`.
- Live end-to-end verification in a booted app against `gemini-3.8-flash-tts` and `gemini-2.5-flash-preview-tts` with `await audio.store()`.
- `uv run pytest tests/ai/ tests/core/test_config_protocols.py -q`, `uv run ruff check`, `uv run ruff format --check`, and `uv run pyrefly check`.
