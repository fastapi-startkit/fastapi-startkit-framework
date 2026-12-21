from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from dotty_dict import dotty

from fastapi_startkit import Config
from fastapi_startkit.support.dataclass import Dataclass

from .audio_factory import (
    AudioFactory,
    ElevenLabsAudioFactory,
    GoogleAudioFactory,
    OpenAIAudioFactory,
)
from .image_factory import (
    GoogleImageFactory,
    ImageFactory,
    MetaImageFactory,
    OpenAIImageFactory,
    StabilityImageFactory,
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


def _default_provider(name: str) -> dict[str, Any] | None:
    from .config.default import AIConfig  # noqa: PLC0415

    provider = AIConfig().providers.get(name)
    return Dataclass.to_dict(provider) if provider is not None else None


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

    @property
    def default_for_key(self) -> str:
        return {
            ModelType.TEXT: "default_for_text",
            ModelType.IMAGE: "default_for_image",
            ModelType.AUDIO: "default_for_audio",
            ModelType.TRANSCRIBE: "default_for_transcription",
            ModelType.EMBEDDINGS: "default_for_embeddings",
            ModelType.DECISIONS: "default_for_classification",
        }[self]


class Lab(StrEnum):
    GOOGLE = "google"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    ELEVENLABS = "elevenlabs"
    BEDROCK = "bedrock"
    OPENAI_COMPATIBLE = "openai-compatible"
    OLLAMA = "ollama"
    STABILITY = "stability"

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
            "stability": "stability",
        }[self.value]

    def get_client_options(self) -> dict[str, str]:
        return LabConfig(self.value, self).get_client_options()

    def get_audio_factory(self, config: LabConfig | None = None) -> AudioFactory:
        lab_config = config or LabConfig(self.value, self)
        api_key = lab_config.setting("key") or None
        base_url = lab_config.setting("url") or None
        match self:
            case Lab.OPENAI:
                return OpenAIAudioFactory(api_key=api_key, base_url=base_url)
            case Lab.OPENAI_COMPATIBLE:
                return OpenAIAudioFactory(api_key=api_key, base_url=base_url, default_voice=None)
            case Lab.GOOGLE:
                return GoogleAudioFactory(api_key=api_key)
            case Lab.ELEVENLABS:
                return ElevenLabsAudioFactory(api_key=api_key)
            case _:
                raise ValueError(
                    f"Unknown audio provider: {lab_config.name!r}. Use 'openai', 'google', 'elevenlabs', or 'openrouter'."
                )

    def get_image_factory(self, config: LabConfig | None = None, model: str | None = None) -> ImageFactory:
        lab_config = config or LabConfig(self.value, self)
        api_key = lab_config.setting("key") or None
        base_url = lab_config.setting("url") or None
        match self:
            case Lab.OPENAI:
                return OpenAIImageFactory(api_key=api_key, base_url=base_url)
            case Lab.OPENAI_COMPATIBLE:
                if lab_config.name == "meta":
                    return MetaImageFactory(
                        api_key=api_key,
                        base_url=base_url,
                        default_model=lab_config.get_model(model, ModelType.IMAGE) or "muse-image-1.0",
                    )
                return OpenAIImageFactory(api_key=api_key, base_url=base_url)
            case Lab.GOOGLE:
                return GoogleImageFactory(api_key=api_key)
            case Lab.STABILITY:
                return StabilityImageFactory()
            case _:
                raise ValueError(
                    f"Unknown image provider: {lab_config.name!r}. Use 'openai', 'google', 'meta', or 'stability'."
                )

    def config(self, provider: str | None = None, model_type: ModelType = ModelType.TEXT) -> LabConfig:
        return LabConfig.resolve(provider or self.value, model_type)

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

    @classmethod
    def resolve(cls, provider: str | None = None, model_type: ModelType = ModelType.TEXT) -> LabConfig:
        name = (
            provider
            or Config.get(f"ai.{model_type.default_for_key}")
            or Config.get(f"ai.{model_type.key}")
            or Config.get("ai.default")
        )
        if name == "gemini" and Config.get("ai.providers.gemini") is None:
            name = "google"
        driver = Config.get(f"ai.providers.{name}.driver")
        if not driver and name and (default := _default_provider(name)):
            driver = default.get("driver")
        driver = driver or name
        if driver not in Lab:
            drivers = ", ".join(lab.value for lab in Lab)
            raise ValueError(f"AI provider {name!r} uses unknown driver {driver!r}. Use one of: {drivers}.")
        return cls(name, Lab(driver))

    @property
    def value(self) -> str:
        return self.name

    def setting(self, key: str) -> Any:
        value = Config.get(f"ai.providers.{self.name}.{key}")
        if (
            value is None
            and Config.get(f"ai.providers.{self.name}") is None
            and (default := _default_provider(self.name))
        ):
            return dotty(default).get(key)
        return value

    def get_api_key(self) -> str:
        key = self.setting("key")
        if not key and self.driver is Lab.OPENAI_COMPATIBLE:
            return KEYLESS_API_KEY
        return key

    def get_model(self, model: str | None = None, model_type: ModelType = ModelType.TEXT) -> str:
        return model or self.setting(f"models.{model_type.default_for_key}") or self.setting(f"models.{model_type.key}")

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
