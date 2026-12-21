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

    def test_config_resolves_provider_lab_config(self):
        from fastapi_startkit.ai.lab import LabConfig

        config = Lab.get_provider("google", ModelType.AUDIO).config()
        self.assertEqual(config, LabConfig("google", Lab.GOOGLE))
        self.assertEqual(config.get_model(model_type=ModelType.AUDIO), "gemini-2.5-flash-preview-tts")

        openrouter_config = Lab.OPENAI.config("openrouter", ModelType.AUDIO)
        self.assertEqual(openrouter_config, LabConfig("openrouter", Lab.OPENAI_COMPATIBLE))
        self.assertEqual(openrouter_config.get_model(model_type=ModelType.AUDIO), "openai/gpt-4o-mini-tts")

    def test_get_model_prefers_default_for_audio(self):
        from fastapi_startkit.ai import GoogleConfig
        from fastapi_startkit.ai.lab import LabConfig

        app().make("config").set(
            "ai",
            AIConfig(providers={"google": GoogleConfig(models={"default_for_audio": "gemini-3.8-live"})}),
        )

        self.assertEqual(
            LabConfig.resolve("google", ModelType.AUDIO).get_model(model_type=ModelType.AUDIO),
            "gemini-3.8-live",
        )

    def test_transcribe_uses_default_for_transcription(self):
        from dataclasses import dataclass

        from fastapi_startkit.ai import GoogleConfig
        from fastapi_startkit.ai.lab import LabConfig

        @dataclass
        class CustomAIConfig(AIConfig):
            default_for_transcription: str = "google"

        app().make("config").set(
            "ai",
            CustomAIConfig(
                providers={"google": GoogleConfig(models={"default_for_transcription": "gemini-2.5-flash"})}
            ),
        )

        lab_config = LabConfig.resolve(model_type=ModelType.TRANSCRIBE)
        self.assertEqual(lab_config, LabConfig("google", Lab.GOOGLE))
        self.assertEqual(lab_config.get_model(model_type=ModelType.TRANSCRIBE), "gemini-2.5-flash")

    def test_classification_uses_default_for_classification(self):
        from dataclasses import dataclass

        from fastapi_startkit.ai import GoogleConfig
        from fastapi_startkit.ai.lab import LabConfig

        @dataclass
        class CustomAIConfig(AIConfig):
            default_for_classification: str = "google"

        app().make("config").set(
            "ai",
            CustomAIConfig(
                providers={"google": GoogleConfig(models={"default_for_classification": "gemini-decision-2"})}
            ),
        )

        lab_config = LabConfig.resolve(model_type=ModelType.DECISIONS)
        self.assertEqual(lab_config, LabConfig("google", Lab.GOOGLE))
        self.assertEqual(lab_config.get_model(model_type=ModelType.DECISIONS), "gemini-decision-2")
