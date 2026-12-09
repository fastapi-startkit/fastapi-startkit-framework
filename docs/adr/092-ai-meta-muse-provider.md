# 092. Meta Model API / Muse provider support

Date: 2026-12-09

## Problem

Applications using Meta's Model API and the Muse model family (`muse-spark-1.3`, `muse-wonder-1.0`, `muse-ember-1.0/1.1`, `muse-image-1.0`, `muse-voice-transcribe-1.0`) have no built-in provider configuration in `fastapi_startkit.ai`. Every app has to assemble `OpenAICompatibleConfig` by hand with the base URL, environment variables, and model defaults.

Image generation and editing also cannot target Meta: `Image._resolve_provider()` only knows `openai`, `google`, and `stability`, `Image` hardcodes `"dall-e-3"` instead of reading the active provider's configured `models["default_image"]`, and callers have no per-call `.provider(name)` override. Meta's `/images/edits` endpoint also differs from OpenAI's multipart upload, expecting a JSON payload with `images: [{"image_url": "data:image/png;base64,..."}]`.

## Alternatives

1. Add a new `Lab.META` enum member and a dedicated chat driver mapping. Rejected because Meta's chat endpoint is OpenAI-compatible at `https://api.meta.ai/v1`; ADR 088 introduced `driver="openai-compatible"` specifically so providers using the OpenAI wire format do not require new `Lab` enum members.
2. Leave Meta as a manual `OpenAICompatibleConfig` recipe in documentation. Rejected because it leaves `muse-image-1.0` generation and JSON data-URI editing unsupported and forces every downstream app to duplicate URL, key fallback, and model defaults.
3. Register `MetaConfig` on `driver="openai-compatible"`, add `MetaImageFactory`, and make `Image` resolve provider-configured image model defaults and support `.provider(name)`.

## Decision

Option 3.

- Add `MetaConfig(Config)` in `ai/config/config.py`:
  - `driver: str = "openai-compatible"`
  - `key: str` read from `META_API_KEY` with fallback to `MODEL_API_KEY` (default `""`, preserved as a string)
  - `url: str` read from `META_BASE_URL` (default `"https://api.meta.ai/v1"`)
  - `models: dict[str, str]` defaults using plain strings consistent with all other providers: `"default": "muse-spark-1.3"`, `"default_image": "muse-image-1.0"`, `"default_transcribe": "muse-voice-transcribe-1.0"`.
- Register `"meta": MetaConfig()` in `AIConfig.providers` (`ai/config/ai.py`) and export `MetaConfig` from `fastapi_startkit.ai` (`ai/__init__.py`).
- Chat, tool binding, and structured output route through `LabConfig.resolve("meta")` -> `Lab.OPENAI_COMPATIBLE` -> `init_chat_model(..., model_provider="openai", base_url=..., api_key=...)` with no changes to `Lab` or `Ai`.
- Add `MetaImageFactory(ImageFactory)` in `ai/image_factory.py`:
  - `generate(...)` calls `AsyncOpenAI(api_key=..., base_url=...).images.generate(model=model, prompt=prompt, size=size, n=1, response_format="b64_json")` and decodes `b64_json`.
  - `edit(...)` sends `POST {base_url}/images/edits` with `httpx.AsyncClient`, `Authorization: Bearer <key>`, and JSON `{"model": model, "prompt": prompt, "images": [{"image_url": "data:image/png;base64,..."}], "n": 1}`, decoding `data[0]["b64_json"]`.
- Update `Image` in `ai/image.py`:
  - Resolve `"meta"` in `_resolve_provider()` to `MetaImageFactory` using `ai.providers["meta"].key` and `.url`.
  - Add `.provider(name)` so callers can select an image provider per call.
  - Default `self._model` to `None` and resolve the active provider's `models["default_image"]` at `generate()` time (preserving `"dall-e-3"` fallback for OpenAI and `"muse-image-1.0"` for Meta), keeping OpenAI, Google, and Stability backwards-compatible.
- Phase 2 scope: audio transcription (`Transcription` with `muse-voice-transcribe-1.0`) is deferred to a follow-up change; `MetaConfig.models["default_transcribe"]` is populated now so configuration stays forward-compatible.

## Implementation

- `fastapi_startkit/src/fastapi_startkit/ai/config/config.py`: add `MetaConfig`.
- `fastapi_startkit/src/fastapi_startkit/ai/config/ai.py`: register `"meta": MetaConfig()` in `AIConfig.providers`.
- `fastapi_startkit/src/fastapi_startkit/ai/__init__.py`: export `MetaConfig`.
- `fastapi_startkit/src/fastapi_startkit/ai/image_factory.py`: add `MetaImageFactory`.
- `fastapi_startkit/src/fastapi_startkit/ai/image.py`: support `"meta"` resolution, config-driven default image model resolution, and `.provider(name)`.

## Validation

- `fastapi_startkit/tests/ai/test_meta_provider.py`: unit tests covering `MetaConfig` defaults and env precedence (`META_API_KEY` over `MODEL_API_KEY`, `META_BASE_URL`), `AIConfig` registration, `LabConfig.resolve("meta")` and `Ai().build()` with Muse model overrides, tools, and structured output, `MetaImageFactory.generate()` and `MetaImageFactory.edit()`, and `Image` resolution via `AI_DEFAULT_IMAGE_PROVIDER=meta`, `.provider("meta")`, `.model(...)`, and OpenAI backwards compatibility.
- `cd fastapi_startkit && uv run pytest tests/ai/ -v`
- `cd fastapi_startkit && uv run pytest --ignore=tests/masoniteorm/postgres --cov` (>=80% coverage)
- `cd fastapi_startkit && uv run pyrefly check`
