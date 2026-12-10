---
name: fastapi-startkit-ai
description: AI agents, providers (including Meta Model API / Muse), structured output, tools, and image generation for fastapi-startkit applications.
---

# AI & Providers

fastapi-startkit provides a unified async AI layer via `AIProvider`, `AIConfig`, `Agent`, and `Image`.

## Setup

Register `AIProvider` in `bootstrap/application.py`:

```python
from fastapi_startkit.ai import AIConfig, AIProvider, MetaConfig
```

## Meta Model API / Muse Provider

The built-in `meta` provider connects to Meta's Model API over the `openai-compatible` driver.

### Environment Variables

```env
AI_PROVIDER=meta
AI_DEFAULT_IMAGE_PROVIDER=meta
META_API_KEY=your-meta-api-key
MODEL_API_KEY=your-fallback-api-key
META_BASE_URL=https://api.meta.ai/v1
```

- `META_API_KEY` takes precedence over `MODEL_API_KEY`.
- `META_BASE_URL` defaults to `https://api.meta.ai/v1`.

### Muse Models

All providers use plain model strings:

| Role | Model |
|------|-------|
| Default chat | `muse-spark-1.3` |
| Chat / reasoning | `muse-wonder-1.0`, `muse-spark-1.1`, `muse-spark-1.2`, `muse-spark-1.3`, `muse-ember-1.0`, `muse-ember-1.1` |
| Default image | `muse-image-1.0` |
| Default transcribe | `muse-voice-transcribe-1.0` |

### Custom Configuration

```python
from fastapi_startkit.ai import AIConfig, MetaConfig

ai_config = AIConfig(
    default="meta",
    default_image="meta",
    providers={
        **AIConfig().providers,
        "meta": MetaConfig(
            models={
                "default": "muse-spark-1.3",
                "default_image": "muse-image-1.0",
                "default_transcribe": "muse-voice-transcribe-1.0",
            },
        ),
    },
)
```

## Agents

Use `@provider("meta")` and `@model(...)` decorators on `Agent` subclasses:

```python
from pydantic import BaseModel
from fastapi_startkit.ai import Agent, model, provider


class Summary(BaseModel):
    headline: str
    points: list[str]


@provider("meta")
@model("muse-spark-1.3")
class SummarizerAgent(Agent):
    def instructions(self) -> str:
        return "Summarize the user text into a headline and bullet points."

    def schema(self):
        return Summary
```

You can switch to any Muse model (`muse-wonder-1.0`, `muse-spark-1.1`, `muse-spark-1.2`, `muse-spark-1.3`, `muse-ember-1.0`, `muse-ember-1.1`) via `@model(...)` or at call time.

## Image Generation & Editing

`Image` resolves the active provider from `AI_DEFAULT_IMAGE_PROVIDER` or per-call via `.provider(name)`, and resolves the default image model from that provider's `models["default_image"]` (`muse-image-1.0` for `meta`). Prefer direct `AIConfig` injection (`Image.of(..., config=ai_config)`) over facades when passing explicit configuration.

```python
from fastapi_startkit.ai import AIConfig, Document, Image


async def generate_banner(ai_config: AIConfig):
    image = await Image.of("A minimalist mountain sunrise", config=ai_config).provider("meta").generate()
    return await image.storePubliclyAs("banner.png")


async def generate_with_model_override():
    return await (
        Image.of("A studio product shot")
        .provider("meta")
        .model("muse-image-1.0")
        .landscape()
        .generate()
    )


async def edit_photo():
    doc = Document.from_path("photo.png")
    return await (
        Image.of("Add warm sunset lighting")
        .provider("meta")
        .attachments([doc])
        .generate()
    )
```
