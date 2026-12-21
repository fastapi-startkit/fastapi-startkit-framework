from __future__ import annotations

import os

from fastapi_startkit.configuration import Config

from dataclasses import dataclass, field

from fastapi_startkit.environment import env


@dataclass
class AnthropicConfig(Config):
    """Configuration for the Anthropic provider."""

    driver: str = "anthropic"
    key: str = env("ANTHROPIC_API_KEY", "", cast=False)
    url: str = env("ANTHROPIC_BASE_URL", "https://api.anthropic.com")

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default": "claude-sonnet-4-6",
        }
    )


@dataclass
class OpenAIConfig(Config):
    """Configuration for the OpenAI provider."""

    driver: str = "openai"
    key: str = env("OPENAI_API_KEY", "", cast=False)
    url: str = env("OPENAI_BASE_URL", "https://api.openai.com/v1")

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default": "gpt-4o",
            "default_image": "dall-e-3",
            "default_audio": "tts-1",
            "default_embeddings": "text-embedding-3-small",
        }
    )


@dataclass
class GoogleConfig(Config):
    """Configuration for the Google / Gemini provider."""

    driver: str = "google"
    key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "")

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default": "gemini-2.5-flash-lite",
            "default_image": "imagen-3.0-generate-002",
            "default_audio": "gemini-2.5-flash-preview-tts",
            "default_embeddings": "gemini-embedding-001",
            "default_decisions": "gemini-decision-1",
        }
    )


@dataclass
class ElevenLabsConfig(Config):
    """Configuration for the ElevenLabs provider."""

    driver: str = "elevenlabs"
    key: str = env("ELEVENLABS_API_KEY", "", cast=False)

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default_audio": "eleven_multilingual_v2",
            "default_transcribe": "scribe_v1",
        }
    )


@dataclass
class BedrockConfig(Config):
    driver: str = "bedrock"
    key: str = env("AWS_BEARER_TOKEN_BEDROCK", "", cast=False)
    region: str = field(default_factory=lambda: os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "")
    access_key_id: str = env("AWS_ACCESS_KEY_ID", "", cast=False)
    secret_access_key: str = env("AWS_SECRET_ACCESS_KEY", "", cast=False)
    session_token: str = env("AWS_SESSION_TOKEN", "", cast=False)
    profile: str = env("AWS_PROFILE", "", cast=False)

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default": os.getenv("AWS_BEDROCK_MODEL") or "us.anthropic.claude-sonnet-4-6",
            "default_embeddings": "amazon.titan-embed-text-v2:0",
        }
    )


@dataclass
class OpenAICompatibleConfig(Config):
    driver: str = "openai-compatible"
    key: str = ""
    url: str = ""

    models: dict[str, str] = field(default_factory=dict)


@dataclass
class OllamaConfig(Config):
    driver: str = "ollama"
    url: str = env("OLLAMA_BASE_URL", "http://localhost:11434")

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default": "llama3.1",
            "default_embeddings": "nomic-embed-text",
        }
    )


@dataclass
class MetaConfig(Config):
    driver: str = "openai-compatible"
    key: str = field(default_factory=lambda: os.getenv("META_API_KEY") or os.getenv("MODEL_API_KEY") or "")
    url: str = env("META_BASE_URL", "https://api.meta.ai/v1")

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default": "muse-spark-1.3",
            "default_image": "muse-image-1.0",
            "default_transcribe": "muse-voice-transcribe-1.0",
        }
    )


@dataclass
class OpenRouterConfig(Config):
    driver: str = "openai-compatible"
    key: str = env("OPENROUTER_API_KEY", "", cast=False)
    url: str = env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

    models: dict[str, str] = field(
        default_factory=lambda: {
            "default_audio": "openai/gpt-4o-mini-tts",
        }
    )
