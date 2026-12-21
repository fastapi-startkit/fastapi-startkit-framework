"""Lab resolves the active provider, model, and LangChain model URL from config."""

import unittest

from fastapi_startkit.ai import AIConfig
from fastapi_startkit.ai.lab import Lab, ModelType
from fastapi_startkit.application import app


class TestLab(unittest.TestCase):
    def setUp(self):
        container = app()
        container.bind("ai", AIConfig())
        container.make("config").set("ai", AIConfig())

    def test_provider_key_maps_google_to_genai(self):
        self.assertEqual(Lab.GOOGLE.get_provider_key(), "google_genai")
        self.assertEqual(Lab.OPENAI.get_provider_key(), "openai")
        self.assertEqual(Lab.ANTHROPIC.get_provider_key(), "anthropic")
        self.assertEqual(Lab.ELEVENLABS.get_provider_key(), "elevenlabs")

    def test_get_model_returns_explicit_override(self):
        self.assertEqual(Lab.GOOGLE.get_model("custom-model"), "custom-model")

    def test_get_model_text_default(self):
        self.assertEqual(Lab.GOOGLE.get_model(), "gemini-2.5-flash-lite")
        self.assertEqual(Lab.ANTHROPIC.get_model(), "claude-sonnet-4-6")
        self.assertEqual(Lab.OPENAI.get_model(), "gpt-4o")

    def test_get_model_image_default(self):
        self.assertEqual(Lab.OPENAI.get_model(model_type=ModelType.IMAGE), "dall-e-3")
        self.assertEqual(Lab.GOOGLE.get_model(model_type=ModelType.IMAGE), "imagen-3.0-generate-002")

    def test_embeddings_model_type_reads_default_embeddings(self):
        self.assertEqual(ModelType.EMBEDDINGS.key, "default_embeddings")

    def test_get_model_embeddings_default(self):
        self.assertEqual(Lab.OPENAI.get_model(model_type=ModelType.EMBEDDINGS), "text-embedding-3-small")
        self.assertEqual(Lab.GOOGLE.get_model(model_type=ModelType.EMBEDDINGS), "gemini-embedding-001")
        self.assertEqual(Lab.BEDROCK.get_model(model_type=ModelType.EMBEDDINGS), "amazon.titan-embed-text-v2:0")

    def test_get_provider_embeddings_uses_default_embeddings(self):
        self.assertIs(Lab.get_provider(model_type=ModelType.EMBEDDINGS), Lab.OPENAI)

    def test_get_provider_uses_config_default(self):
        self.assertEqual(Lab.get_provider().value, "google")

    def test_get_provider_explicit_wins(self):
        self.assertIs(Lab.get_provider("anthropic"), Lab.ANTHROPIC)

    def test_get_model_url_text(self):
        self.assertEqual(Lab.get_model_url(), "google_genai:gemini-2.5-flash-lite")
        self.assertEqual(Lab.get_model_url("anthropic"), "anthropic:claude-sonnet-4-6")

    def test_get_config_returns_name_driver_url_and_model(self):
        from fastapi_startkit.ai import OpenRouterConfig
        from fastapi_startkit.ai.lab import LabConfig

        cfg = Lab.get_config(
            provider="openrouter",
            type=ModelType.AUDIO,
            config=AIConfig(providers={"openrouter": OpenRouterConfig(key="or-key")}),
        )

        self.assertIsInstance(cfg, LabConfig)
        self.assertEqual(cfg.name, "openrouter")
        self.assertIs(cfg.driver, Lab.OPENAI_COMPATIBLE)
        self.assertEqual(cfg.url, "https://openrouter.ai/api/v1")
        self.assertEqual(cfg.api_key, "or-key")
        self.assertEqual(cfg.model, "openai/gpt-4o-mini-tts")

    def test_get_config_explicit_model_overrides_default(self):
        cfg = Lab.get_config(model="tts-1-hd", provider="openai", type=ModelType.AUDIO)

        self.assertEqual(cfg.name, "openai")
        self.assertIs(cfg.driver, Lab.OPENAI)
        self.assertEqual(cfg.url, "https://api.openai.com/v1")
        self.assertEqual(cfg.model, "tts-1-hd")

    def test_get_config_aliases_gemini_to_google_only_when_unconfigured(self):
        import os
        from unittest.mock import patch

        from fastapi_startkit.ai import GoogleConfig, OpenAICompatibleConfig

        aliased = Lab.get_config(
            provider="gemini",
            type=ModelType.AUDIO,
            config=AIConfig(providers={"google": GoogleConfig(key="g-key")}),
        )
        self.assertEqual(aliased.name, "gemini")
        self.assertIs(aliased.driver, Lab.GOOGLE)
        self.assertEqual(aliased.api_key, "g-key")
        self.assertEqual(aliased.model, "gemini-2.5-flash-preview-tts")

        with patch.dict(os.environ, {"GEMINI_API_KEY": "env-secret"}):
            explicit = Lab.get_config(
                provider="gemini",
                type=ModelType.AUDIO,
                config=AIConfig(providers={"gemini": OpenAICompatibleConfig(key="", url="https://proxy.example/v1")}),
            )
        self.assertEqual(explicit.name, "gemini")
        self.assertIs(explicit.driver, Lab.OPENAI_COMPATIBLE)
        self.assertEqual(explicit.url, "https://proxy.example/v1")
        self.assertIsNone(explicit.api_key)
        self.assertIsNone(explicit.model)

    def test_get_config_unknown_provider_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "unknown driver"):
            Lab.get_config(provider="unknown", type=ModelType.AUDIO)

    def test_get_config_raises_when_no_provider_is_configured(self):
        with self.assertRaisesRegex(ValueError, "No AI provider configured for 'audio'"):
            Lab.get_config(
                type=ModelType.AUDIO,
                config=AIConfig(default="", default_audio=""),
            )
