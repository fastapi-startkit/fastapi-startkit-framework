from dataclasses import dataclass
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from fastapi_startkit.ai import AIConfig
from fastapi_startkit.ai.config.ai import AIConfig as AIConfigProtocol
from fastapi_startkit.ai.providers.ai_provider import AIProvider
from fastapi_startkit.application import Application
from fastapi_startkit.configuration.config import Config
from fastapi_startkit.container.container import Container
from fastapi_startkit.support import Provider


class TestAIProvider(unittest.TestCase):
    def setUp(self):
        original = Container._instance
        self.addCleanup(setattr, Container, "_instance", original)

    def test_ai_provider_is_a_provider(self):
        self.assertTrue(issubclass(AIProvider, Provider))

    def test_ai_provider_key(self):
        self.assertEqual(AIProvider.provider_key, "ai")

    def test_config_validates_and_merges_default_ai_config(self):
        fake_config = MagicMock()
        fake_app = MagicMock()
        fake_app.make.return_value = fake_config

        provider = AIProvider(fake_app)
        resolved = provider.config()

        self.assertIsInstance(resolved, AIConfig)
        self.assertIsInstance(resolved, AIConfigProtocol)
        fake_app.make.assert_called_with("config")
        fake_config.merge_with.assert_called_once()
        path, source = fake_config.merge_with.call_args[0]
        self.assertEqual(path, "ai")
        self.assertEqual(source["default"], AIConfig().default)
        fake_app.bind.assert_any_call(AIConfigProtocol, resolved)
        fake_app.bind.assert_any_call(AIConfig, resolved)

    def test_config_rejects_invalid_config(self):
        @dataclass
        class InvalidConfig:
            default: str = "openai"

        provider = AIProvider(MagicMock(), config=InvalidConfig())

        with self.assertRaisesRegex(TypeError, "AIProvider requires AIConfig; missing attributes:"):
            provider.config()

    def test_register_does_not_raise(self):
        provider = AIProvider(MagicMock())
        provider.register()

    def test_boot_publishes_default_config(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app = Application(base_path=str(root), providers=[AIProvider])

        published = app.published_resources.get("ai", {})
        self.assertIn("config/ai.py", published.values())
        source_path = next(path for path, target in published.items() if target == "config/ai.py")
        self.assertTrue(Path(source_path).is_file())

    def test_application_boots_ai_provider_with_default_config(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app = Application(base_path=str(root), providers=[AIProvider])

        ai = Config.get("ai")
        self.assertIsNotNone(ai)
        self.assertEqual(ai["default"], AIConfig().default)
        self.assertIn("providers", ai)
        self.assertIsInstance(app.make(AIConfigProtocol), AIConfig)

    def test_application_boots_ai_provider_with_custom_config(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        custom = AIConfig(default="openai", default_audio="openrouter")
        app = Application(base_path=str(root), providers=[(AIProvider, custom)])

        self.assertIs(app.make(AIConfigProtocol), custom)
        self.assertEqual(Config.get("ai.default"), "openai")
        self.assertEqual(Config.get("ai.default_audio"), "openrouter")
