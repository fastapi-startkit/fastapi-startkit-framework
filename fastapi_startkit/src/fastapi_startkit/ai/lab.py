from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from dotty_dict import Dotty

from fastapi_startkit import Config

from .config.config import (
    AnthropicConfig,
    BedrockConfig,
    ElevenLabsConfig,
    GoogleConfig,
    MetaConfig,
    OllamaConfig,
    OpenAIConfig,
    OpenRouterConfig,
)

CLIENT_OPTIONS: dict[str, dict[str, str]] = {
    "bedrock": {
        "region": "region_name",
        "access_key_id": "aws_access_key_id",
        "secret_access_key": "aws_secret_access_key",
        "session_token": "aws_session_token",
        "profile": "credentials_profile_name",
    },
    "openai-compatible": {"url": "base_url"},
    "ollama": {"url": "base_url"},
}

CHAT_OPTIONS: dict[str, dict[str, str]] = {
    "openai": {"url": "base_url"},
}

KEYLESS_API_KEY = "not-needed"

_UNSET = object()

_BuiltinProviderConfig = (
    OpenAIConfig
    | GoogleConfig
    | AnthropicConfig
    | ElevenLabsConfig
    | BedrockConfig
    | OllamaConfig
    | MetaConfig
    | OpenRouterConfig
)

_PROVIDER_ALIASES: dict[str, str] = {
    "gemini": "google",
}

_BUILTIN_PROVIDERS: dict[str, type[_BuiltinProviderConfig]] = {
    "openai": OpenAIConfig,
    "google": GoogleConfig,
    "anthropic": AnthropicConfig,
    "elevenlabs": ElevenLabsConfig,
    "bedrock": BedrockConfig,
    "ollama": OllamaConfig,
    "meta": MetaConfig,
    "openrouter": OpenRouterConfig,
}


class ModelType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"
    TRANSCRIBE = "transcribe"
    EMBEDDINGS = "embeddings"
    DECISIONS = "decisions"

    @property
    def key(self) -> str:
        return {
            ModelType.TEXT: "default",
            ModelType.IMAGE: "default_image",
            ModelType.AUDIO: "default_audio",
            ModelType.TRANSCRIBE: "default_transcribe",
            ModelType.EMBEDDINGS: "default_embeddings",
            ModelType.DECISIONS: "default_decisions",
        }[self]


_DEFAULT_PROVIDERS: dict[ModelType, str] = {
    ModelType.TEXT: "google",
    ModelType.IMAGE: "openai",
    ModelType.AUDIO: "openai",
    ModelType.TRANSCRIBE: "openai",
    ModelType.EMBEDDINGS: "openai",
    ModelType.DECISIONS: "google",
}


def _read_attr(source: object, key: str) -> Any:
    if isinstance(source, (Mapping, Dotty)):
        return source.get(key)
    return getattr(source, key, None)


def _read_str(source: object, key: str) -> str | None:
    value = _read_attr(source, key)
    return value if isinstance(value, str) and value else None


def _load_ai_config(config: Any) -> Any:
    if config is not _UNSET:
        return config
    try:
        return Config.get("ai")
    except Exception:
        return None


def _resolve_provider_name(ai_config: Any, provider: str | None, model_type: ModelType) -> str:
    if provider:
        return provider
    for attr in (f"default_for_{model_type.value}", model_type.key, "default"):
        if name := _read_str(ai_config, attr):
            return name
    return _DEFAULT_PROVIDERS[model_type]


class Lab(StrEnum):
    GOOGLE = "google"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    ELEVENLABS = "elevenlabs"
    BEDROCK = "bedrock"
    OPENAI_COMPATIBLE = "openai-compatible"
    OLLAMA = "ollama"

    def get_api_key(self) -> str:
        return LabConfig(self.value, self).get_api_key()

    def get_model(self, model: str | None = None, model_type: ModelType = ModelType.TEXT) -> str:
        return LabConfig(self.value, self).get_model(model, model_type)

    def get_provider_key(self) -> str:
        return {
            "anthropic": "anthropic",
            "openai": "openai",
            "google": "google_genai",
            "elevenlabs": "elevenlabs",
            "bedrock": "bedrock_converse",
            "openai-compatible": "openai",
            "ollama": "ollama",
        }[self.value]

    def get_client_options(self) -> dict[str, str]:
        return LabConfig(self.value, self).get_client_options()

    @staticmethod
    def get_config(
        model: str | None = None,
        provider: str | None = None,
        type: ModelType = ModelType.TEXT,
        config: Any = _UNSET,
    ) -> LabConfig:
        ai_config = _load_ai_config(config)
        name = _resolve_provider_name(ai_config, provider, type)
        providers = _read_attr(ai_config, "providers")
        cfg = _read_attr(providers, name)
        lookup_name = name
        if cfg is None:
            lookup_name = _PROVIDER_ALIASES.get(name, name)
            cfg = _read_attr(providers, lookup_name) if lookup_name != name else None
            if cfg is None and lookup_name in _BUILTIN_PROVIDERS:
                cfg = _BUILTIN_PROVIDERS[lookup_name]()

        builtin = _BUILTIN_PROVIDERS.get(lookup_name)
        driver_name = _read_str(cfg, "driver") or (builtin.driver if builtin is not None else lookup_name)
        if driver_name not in Lab:
            drivers = ", ".join(lab.value for lab in Lab)
            raise ValueError(f"AI provider {name!r} uses unknown driver {driver_name!r}. Use one of: {drivers}.")

        models = _read_attr(cfg, "models")
        return LabConfig(
            name=name,
            driver=Lab(driver_name),
            url=_read_str(cfg, "url"),
            api_key=_read_str(cfg, "key"),
            model=model or _read_str(models, type.key),
        )

    @staticmethod
    def get_provider(provider: str | None = None, model_type: ModelType = ModelType.TEXT) -> Lab:
        return LabConfig.resolve(provider, model_type).driver

    @staticmethod
    def get_model_url(
        provider: str | None = None,
        model: str | None = None,
        model_type: ModelType = ModelType.TEXT,
    ) -> str:
        return LabConfig.resolve(provider, model_type).get_model_url(model, model_type)


@dataclass(frozen=True)
class LabConfig:
    name: str
    driver: Lab
    url: str | None = None
    api_key: str | None = None
    model: str | None = None

    @classmethod
    def resolve(cls, provider: str | None = None, model_type: ModelType = ModelType.TEXT) -> LabConfig:
        name = provider or Config.get(f"ai.{model_type.key}")
        driver = Config.get(f"ai.providers.{name}.driver") or name
        if driver not in Lab:
            drivers = ", ".join(lab.value for lab in Lab)
            raise ValueError(f"AI provider {name!r} uses unknown driver {driver!r}. Use one of: {drivers}.")
        return cls(name, Lab(driver))

    @property
    def value(self) -> str:
        return self.name

    def setting(self, key: str):
        return Config.get(f"ai.providers.{self.name}.{key}")

    def get_api_key(self) -> str:
        key = self.api_key if self.api_key is not None else self.setting("key")
        if not key and self.driver is Lab.OPENAI_COMPATIBLE:
            return KEYLESS_API_KEY
        return key

    def get_model(self, model: str | None = None, model_type: ModelType = ModelType.TEXT) -> str:
        return model or self.model or self.setting(f"models.{model_type.key}")

    def get_provider_key(self) -> str:
        return self.driver.get_provider_key()

    def get_client_options(self) -> dict[str, str]:
        return self._options(CLIENT_OPTIONS)

    def get_chat_options(self) -> dict[str, str]:
        return {**self.get_client_options(), **self._options(CHAT_OPTIONS)}

    def get_model_url(self, model: str | None = None, model_type: ModelType = ModelType.TEXT) -> str:
        return f"{self.get_provider_key()}:{self.get_model(model, model_type)}"

    def _options(self, mapping: dict[str, dict[str, str]]) -> dict[str, str]:
        options: dict[str, str] = {}
        for setting, option in mapping.get(self.driver.value, {}).items():
            value = self.setting(setting)
            if value:
                options[option] = value
        return options
