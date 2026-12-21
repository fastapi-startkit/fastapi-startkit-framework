from dataclasses import dataclass, field

from fastapi_startkit.ai import (
    AnthropicConfig,
    BedrockConfig,
    ElevenLabsConfig,
    GoogleConfig,
    MetaConfig,
    OllamaConfig,
    OpenAIConfig,
    OpenRouterConfig,
)
from fastapi_startkit.configuration import Config
from fastapi_startkit.environment import env


@dataclass
class AIConfig(Config):
    default: str = env("AI_PROVIDER", "google")
    default_image: str = env("AI_DEFAULT_IMAGE_PROVIDER", "openai")
    default_audio: str = env("AI_DEFAULT_AUDIO_PROVIDER", "openai")
    default_transcribe: str = env("AI_DEFAULT_TRANSCRIBE_PROVIDER", "openai")
    default_embeddings: str = env("AI_DEFAULT_EMBEDDINGS_PROVIDER", "openai")

    providers: dict[str, Config] = field(
        default_factory=lambda: {
            "google": GoogleConfig(),
            "openai": OpenAIConfig(),
            "anthropic": AnthropicConfig(),
            "elevenlabs": ElevenLabsConfig(),
            "bedrock": BedrockConfig(),
            "ollama": OllamaConfig(),
            "meta": MetaConfig(),
            "openrouter": OpenRouterConfig(),
        }
    )
