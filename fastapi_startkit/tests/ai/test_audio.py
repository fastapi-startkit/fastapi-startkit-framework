"""Tests for the Audio generation API (Audio, AudioResponse)."""

from __future__ import annotations

import os
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi_startkit.ai import Audio, AudioResponse


# ─── Shared helpers ───────────────────────────────────────────────────────────


def _fake_audio_bytes() -> bytes:
    return b"ID3\x03\x00"  # minimal MP3 magic


def _mock_provider(result: bytes | None = None) -> MagicMock:
    """Return a mock AudioFactory."""
    p = MagicMock()
    p.synthesize = AsyncMock(return_value=result if result is not None else _fake_audio_bytes())
    return p


# ─── Audio builder — chainable API ────────────────────────────────────────────


class TestAudioBuilder(IsolatedAsyncioTestCase):
    def test_of_returns_audio_instance(self):
        audio = Audio.of("Hello world")
        assert isinstance(audio, Audio)
        assert audio._text == "Hello world"

    def test_default_voice_is_alloy(self):
        assert Audio.of("Hello")._voice == "alloy"

    def test_female_sets_nova_voice(self):
        assert Audio.of("Hello").female()._voice == "nova"

    def test_male_sets_onyx_voice(self):
        assert Audio.of("Hello").male()._voice == "onyx"

    def test_voice_sets_explicit_voice(self):
        assert Audio.of("Hello").voice("shimmer")._voice == "shimmer"

    def test_voice_overrides_previous_setting(self):
        assert Audio.of("Hello").female().voice("echo")._voice == "echo"

    def test_model_override(self):
        assert Audio.of("Hello").model("tts-1-hd")._model == "tts-1-hd"

    def test_speed_override(self):
        assert Audio.of("Hello").speed(1.5)._speed == 1.5

    def test_format_override(self):
        assert Audio.of("Hello").format("opus")._response_format == "opus"

    def test_provider_override(self):
        self.assertEqual(Audio.of("Hello").provider("openrouter")._provider, "openrouter")

    def test_chainable_methods_return_self(self):
        audio = Audio.of("Hello")
        assert audio.female() is audio
        assert audio.male() is audio
        assert audio.voice("alloy") is audio
        assert audio.model("tts-1") is audio
        self.assertIs(audio.provider("openrouter"), audio)
        assert audio.speed(1.0) is audio
        assert audio.format("mp3") is audio


# ─── Audio.generate() ─────────────────────────────────────────────────────────


class TestAudioGeneration(IsolatedAsyncioTestCase):
    async def test_generate_calls_provider_and_returns_response(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            result = await Audio.of("Hello world").generate()

        assert isinstance(result, AudioResponse)
        assert result.data == _fake_audio_bytes()
        provider.synthesize.assert_called_once()

    async def test_generate_passes_text_to_provider(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hello world").generate()

        assert provider.synthesize.call_args[1]["text"] == "Hello world"

    async def test_generate_female_passes_nova_voice(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").female().generate()

        assert provider.synthesize.call_args[1]["voice"] == "nova"

    async def test_generate_male_passes_onyx_voice(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").male().generate()

        assert provider.synthesize.call_args[1]["voice"] == "onyx"

    async def test_generate_explicit_voice(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").voice("shimmer").generate()

        assert provider.synthesize.call_args[1]["voice"] == "shimmer"

    async def test_generate_passes_speed(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").speed(1.25).generate()

        assert provider.synthesize.call_args[1]["speed"] == 1.25

    async def test_generate_passes_format(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").format("opus").generate()

        assert provider.synthesize.call_args[1]["fmt"] == "opus"

    async def test_generate_hd_model(self):
        provider = _mock_provider()

        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").model("tts-1-hd").generate()

        assert provider.synthesize.call_args[1]["model"] == "tts-1-hd"


# ─── AudioResponse storage methods ────────────────────────────────────────────


class TestAudioResult(IsolatedAsyncioTestCase):
    async def test_store_writes_to_temp_when_no_storage(self):
        resp = AudioResponse(data=_fake_audio_bytes())

        path = await resp.store()

        assert os.path.exists(path)
        with open(path, "rb") as f:
            assert f.read() == _fake_audio_bytes()
        os.remove(path)

    async def test_store_as_uses_given_name(self):
        resp = AudioResponse(data=_fake_audio_bytes())

        with patch.object(resp, "_save_sync") as mock_save:
            mock_save.return_value = "/tmp/greeting.mp3"
            await resp.storeAs("greeting.mp3")

        mock_save.assert_called_once_with("greeting.mp3", "local")

    async def test_store_publicly_as_uses_public_disk(self):
        resp = AudioResponse(data=_fake_audio_bytes())

        with patch.object(resp, "_save_sync") as mock_save:
            mock_save.return_value = "/tmp/greeting.mp3"
            await resp.storePubliclyAs("greeting.mp3")

        mock_save.assert_called_once_with("greeting.mp3", "public")

    async def test_store_publicly_uses_public_disk(self):
        resp = AudioResponse(data=_fake_audio_bytes())

        with patch.object(resp, "_save_sync") as mock_save:
            mock_save.return_value = "/tmp/auto.mp3"
            await resp.storePublicly()

        _, disk = mock_save.call_args[0]
        assert disk == "public"

    async def test_store_auto_filename_has_mp3_ext(self):
        resp = AudioResponse(data=_fake_audio_bytes(), fmt="mp3")

        with patch.object(resp, "_save_sync") as mock_save:
            mock_save.return_value = "/tmp/auto.mp3"
            await resp.store()

        name, _ = mock_save.call_args[0]
        assert name.endswith(".mp3")

    async def test_store_uses_storage_facade_when_available(self):
        resp = AudioResponse(data=_fake_audio_bytes())
        mock_disk = MagicMock()

        with patch("fastapi_startkit.ai.audio.Storage") as mock_storage_cls:
            mock_storage_cls.disk.return_value = mock_disk
            await resp.storeAs("hello.mp3")

        mock_storage_cls.disk.assert_called_once_with("local")
        mock_disk.put.assert_called_once_with("hello.mp3", _fake_audio_bytes())


# ─── GoogleAudioFactory ───────────────────────────────────────────────────────


class TestGoogleAudioFactory(IsolatedAsyncioTestCase):
    async def test_synthesize_returns_wav_bytes(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        fake_pcm = b"\x00\x01" * 100  # 200 bytes of fake PCM16

        mock_part = MagicMock()
        mock_part.inline_data.data = fake_pcm
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]

        provider = GoogleAudioFactory(api_key="test-key")

        with patch.dict(
            "sys.modules",
            {"google": MagicMock(), "google.genai": MagicMock(), "google.genai.types": MagicMock()},
        ):
            with patch(
                "fastapi_startkit.ai.audio_factory.asyncio.to_thread",
                new=AsyncMock(return_value=mock_response),
            ):
                result = await provider.synthesize("Hello world", "nova", "gemini-2.5-flash-preview-tts", 1.0, "mp3")

        assert result[:4] == b"RIFF"
        assert result[8:12] == b"WAVE"

    def test_voice_map_covers_openai_aliases(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        provider = GoogleAudioFactory()
        assert provider._VOICE_MAP["nova"] == "Aoede"
        assert provider._VOICE_MAP["onyx"] == "Fenrir"
        assert provider._VOICE_MAP["alloy"] == "Kore"

    def test_unknown_voice_passed_through(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        provider = GoogleAudioFactory()
        assert provider._VOICE_MAP.get("Zephyr", "Zephyr") == "Zephyr"

    async def test_audio_builder_resolves_google_factory(self):
        mock_ai_config = MagicMock()
        mock_ai_config.default_audio = "google"
        mock_ai_config.providers = {
            "google": MagicMock(key="gkey"),
            "openai": MagicMock(key=""),
            "elevenlabs": MagicMock(key=""),
        }

        with patch("fastapi_startkit.ai.audio.Config") as mock_config:
            mock_config.get.return_value = mock_ai_config
            from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

            provider = Audio.of("test")._resolve_provider()

        assert isinstance(provider, GoogleAudioFactory)


# ─── _pcm_to_wav helper ───────────────────────────────────────────────────────


class TestPcmToWav(IsolatedAsyncioTestCase):
    def test_wav_header_structure(self):
        from fastapi_startkit.ai.audio_factory import _pcm_to_wav

        pcm = b"\x00\x00" * 24000  # 1 second of silence at 24 kHz mono 16-bit
        wav = _pcm_to_wav(pcm)

        assert wav[:4] == b"RIFF"
        assert wav[8:12] == b"WAVE"
        assert wav[12:16] == b"fmt "
        assert wav[36:40] == b"data"

    def test_wav_size_matches_pcm(self):
        from fastapi_startkit.ai.audio_factory import _pcm_to_wav

        pcm = b"\x01\x02" * 100
        wav = _pcm_to_wav(pcm)
        assert len(wav) == 44 + len(pcm)


# ─── ElevenLabsAudioFactory ───────────────────────────────────────────────────


class TestElevenLabsAudioFactory(IsolatedAsyncioTestCase):
    async def test_synthesize_joins_audio_chunks(self):
        from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory

        fake_chunks = [b"chunk1", b"chunk2", b"chunk3"]
        mock_elevenlabs_module = MagicMock()
        provider = ElevenLabsAudioFactory(api_key="test-key")

        with patch.dict(
            "sys.modules",
            {"elevenlabs": mock_elevenlabs_module, "elevenlabs.client": mock_elevenlabs_module},
        ):
            with patch(
                "fastapi_startkit.ai.audio_factory.asyncio.to_thread",
                new=AsyncMock(return_value=iter(fake_chunks)),
            ):
                result = await provider.synthesize("Hello", "nova", "eleven_multilingual_v2", 1.0, "mp3")

        assert result == b"chunk1chunk2chunk3"

    def test_voice_map_covers_openai_aliases(self):
        from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory

        provider = ElevenLabsAudioFactory()
        assert "nova" in provider._VOICE_MAP
        assert "onyx" in provider._VOICE_MAP
        assert "echo" in provider._VOICE_MAP

    def test_direct_voice_id_passed_through(self):
        from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory

        provider = ElevenLabsAudioFactory()
        direct_id = "some-custom-voice-id"
        assert provider._VOICE_MAP.get(direct_id, direct_id) == direct_id

    async def test_audio_builder_resolves_elevenlabs_factory(self):
        mock_ai_config = MagicMock()
        mock_ai_config.default_audio = "elevenlabs"
        mock_ai_config.providers = {
            "google": MagicMock(key=""),
            "openai": MagicMock(key=""),
            "elevenlabs": MagicMock(key="elkey"),
        }

        with patch("fastapi_startkit.ai.audio.Config") as mock_config:
            mock_config.get.return_value = mock_ai_config
            from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory

            provider = Audio.of("test")._resolve_provider()

        assert isinstance(provider, ElevenLabsAudioFactory)
        assert provider._api_key == "elkey"


class TestOpenRouterAudio(IsolatedAsyncioTestCase):
    def test_openrouter_config_defaults(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig

        env = {k: v for k, v in os.environ.items() if k not in ("OPENROUTER_API_KEY", "OPENROUTER_BASE_URL")}
        with patch.dict(os.environ, env, clear=True):
            cfg = OpenRouterConfig()

        self.assertEqual(cfg.driver, "openai-compatible")
        self.assertEqual(cfg.key, "")
        self.assertEqual(cfg.url, "https://openrouter.ai/api/v1")
        self.assertEqual(cfg.models, {"default_audio": "openai/gpt-4o-mini-tts"})
        self.assertIn("openrouter", AIConfig().providers)
        self.assertIsInstance(AIConfig().providers["openrouter"], OpenRouterConfig)

    def test_openrouter_config_env_overrides(self):
        from fastapi_startkit.ai import OpenRouterConfig

        with patch.dict(
            os.environ,
            {
                "OPENROUTER_API_KEY": "or-env-key",
                "OPENROUTER_BASE_URL": "https://openrouter-proxy.example/api/v1",
            },
        ):
            cfg = OpenRouterConfig()

        self.assertEqual(cfg.key, "or-env-key")
        self.assertEqual(cfg.url, "https://openrouter-proxy.example/api/v1")

    def test_provider_override_resolves_openrouter_factory(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        ai_config = AIConfig(
            default_audio="openai",
            providers={
                "openrouter": OpenRouterConfig(
                    key="or-test-key",
                    url="https://openrouter.ai/api/v1",
                )
            },
        )

        with patch("fastapi_startkit.ai.audio.Config") as mock_config:
            mock_config.get.return_value = ai_config
            provider = Audio.of("Hello").provider("openrouter")._resolve_provider()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertEqual(provider._api_key, "or-test-key")
        self.assertEqual(provider._base_url, "https://openrouter.ai/api/v1")

    def test_default_audio_openrouter_without_provider_override(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        ai_config = AIConfig(
            default_audio="openrouter",
            providers={
                "openrouter": OpenRouterConfig(
                    key="or-default-key",
                    url="https://openrouter.ai/api/v1",
                )
            },
        )

        with patch("fastapi_startkit.ai.audio.Config") as mock_config:
            mock_config.get.return_value = ai_config
            provider = Audio.of("Hello")._resolve_provider()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertEqual(provider._api_key, "or-default-key")
        self.assertEqual(provider._base_url, "https://openrouter.ai/api/v1")

    def test_openrouter_falls_back_to_env_when_unbooted(self):
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        with (
            patch("fastapi_startkit.ai.audio.Config", None),
            patch.dict(
                os.environ,
                {"OPENROUTER_API_KEY": "or-standalone-key"},
            ),
        ):
            provider = Audio.of("Hello").provider("openrouter")._resolve_provider()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertEqual(provider._api_key, "or-standalone-key")
        self.assertEqual(provider._base_url, "https://openrouter.ai/api/v1")

    def test_resolve_model_precedence(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig

        ai_config = AIConfig(
            default_audio="openai",
            providers={
                "openrouter": OpenRouterConfig(
                    key="or-key",
                    models={"default_audio": "openrouter/custom-tts"},
                )
            },
        )

        self.assertEqual(
            Audio.of("Hi", config=ai_config)
            .provider("openrouter")
            .model("qwen/qwen-audio-3.1-tts-next")
            ._resolve_model(),
            "qwen/qwen-audio-3.1-tts-next",
        )
        self.assertEqual(
            Audio.of("Hi", config=ai_config).provider("openrouter")._resolve_model(),
            "openrouter/custom-tts",
        )
        self.assertEqual(Audio.of("Hi", config=ai_config).provider("openai")._resolve_model(), "tts-1")

        with patch("fastapi_startkit.ai.audio.Config", None):
            self.assertEqual(Audio.of("Hi").provider("openrouter")._resolve_model(), "openai/gpt-4o-mini-tts")
            self.assertEqual(Audio.of("Hi").provider("elevenlabs")._resolve_model(), "eleven_multilingual_v2")
            self.assertEqual(Audio.of("Hi")._resolve_model(), "tts-1")

    async def test_generate_resolves_ai_config_once(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig

        ai_config = AIConfig(
            default_audio="openrouter",
            providers={"openrouter": OpenRouterConfig(key="or-once-key")},
        )
        mock_speech_response = MagicMock()
        mock_speech_response.read.return_value = _fake_audio_bytes()
        mock_client = MagicMock()
        mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
        mock_openai_mod = MagicMock()
        mock_openai_mod.AsyncOpenAI.return_value = mock_client

        with (
            patch("fastapi_startkit.ai.audio.Config") as mock_config,
            patch.dict("sys.modules", {"openai": mock_openai_mod}),
        ):
            mock_config.get.return_value = ai_config
            await Audio.of("Hello").generate()

        mock_config.get.assert_called_once_with("ai")

    async def test_generate_with_openrouter_and_explicit_model_and_speed(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig

        ai_config = AIConfig(
            providers={
                "openrouter": OpenRouterConfig(
                    key="or-live-key",
                    url="https://openrouter.ai/api/v1",
                )
            }
        )
        mock_speech_response = MagicMock()
        mock_speech_response.read.return_value = _fake_audio_bytes()
        mock_client = MagicMock()
        mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
        mock_openai_mod = MagicMock()
        mock_openai_mod.AsyncOpenAI.return_value = mock_client

        with patch.dict("sys.modules", {"openai": mock_openai_mod}):
            audio = await (
                Audio.of("Chapter one. The storm had passed by morning.", config=ai_config)
                .provider("openrouter")
                .model("qwen/qwen-audio-3.1-tts-next")
                .speed(0.9)
                .generate()
            )

        self.assertIsInstance(audio, AudioResponse)
        self.assertEqual(audio.data, _fake_audio_bytes())
        mock_openai_mod.AsyncOpenAI.assert_called_once_with(
            api_key="or-live-key",
            base_url="https://openrouter.ai/api/v1",
        )
        mock_client.audio.speech.create.assert_awaited_once_with(
            model="qwen/qwen-audio-3.1-tts-next",
            voice="alloy",
            input="Chapter one. The storm had passed by morning.",
            speed=0.9,
            response_format="mp3",
        )

    def test_unknown_provider_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, "openrouter"):
            Audio.of("Hello").provider("unknown")._resolve_provider()

    def test_default_for_audio_overrides_inherited_default_audio(self):
        from dataclasses import dataclass

        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        @dataclass
        class CustomAIConfig(AIConfig):
            default: str = "google"
            default_for_audio: str = "google"

        ai_config = CustomAIConfig(providers={"google": GoogleConfig(key="g-key")})

        self.assertEqual(Audio.of("Hello", config=ai_config)._resolve_provider_name(), "google")
        provider = Audio.of("Hello", config=ai_config)._resolve_provider()
        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "g-key")

    def test_default_fallback_when_default_audio_is_empty(self):
        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        ai_config = AIConfig(
            default="google",
            default_audio="",
            providers={"google": GoogleConfig(key="g-fallback-key")},
        )

        self.assertEqual(Audio.of("Hello", config=ai_config)._resolve_provider_name(), "google")
        provider = Audio.of("Hello", config=ai_config)._resolve_provider()
        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "g-fallback-key")

    def test_custom_provider_name_resolves_through_driver(self):
        from fastapi_startkit.ai import AIConfig, GoogleConfig, OpenAICompatibleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory, OpenAIAudioFactory

        ai_config = AIConfig(
            default_audio="gemini",
            providers={
                "gemini": GoogleConfig(key="gem-key"),
                "my-tts": OpenAICompatibleConfig(key="tts-key", url="https://tts.example/v1"),
            },
        )

        gem_provider = Audio.of("Hello", config=ai_config)._resolve_provider()
        self.assertIsInstance(gem_provider, GoogleAudioFactory)
        self.assertEqual(gem_provider._api_key, "gem-key")

        custom_provider = Audio.of("Hello", config=ai_config).provider("my-tts")._resolve_provider()
        self.assertIsInstance(custom_provider, OpenAIAudioFactory)
        self.assertEqual(custom_provider._api_key, "tts-key")
        self.assertEqual(custom_provider._base_url, "https://tts.example/v1")

    def test_gemini_alias_resolves_to_google_factory_and_model(self):
        from dataclasses import dataclass

        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        @dataclass
        class CustomAIConfig(AIConfig):
            default: str = "gemini"
            default_for_audio: str = "gemini"

        ai_config = CustomAIConfig(providers={"google": GoogleConfig(key="g-env-key")})

        audio = Audio.of("Hello", config=ai_config)
        provider = audio._resolve_provider()
        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "g-env-key")
        self.assertEqual(audio._resolve_model(), "gemini-2.5-flash-preview-tts")
        self.assertEqual(
            Audio.of("Hello", config=ai_config).provider("google")._resolve_model(),
            "gemini-2.5-flash-preview-tts",
        )
        self.assertEqual(GoogleConfig().models["default_audio"], "gemini-2.5-flash-preview-tts")

    def test_gemini_falls_back_to_env_when_unbooted(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        with (
            patch("fastapi_startkit.ai.audio.Config", None),
            patch.dict(os.environ, {"GEMINI_API_KEY": "gem-standalone-key"}),
        ):
            audio = Audio.of("Hello").provider("gemini")
            provider = audio._resolve_provider()

        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "gem-standalone-key")
        self.assertEqual(audio._resolve_model(), "gemini-2.5-flash-preview-tts")

    def test_explicit_gemini_custom_driver_does_not_inherit_google_defaults(self):
        from fastapi_startkit.ai import AIConfig, OpenAICompatibleConfig
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        ai_config = AIConfig(
            providers={
                "gemini": OpenAICompatibleConfig(key="", url="https://proxy.example/v1"),
            }
        )

        with patch.dict(os.environ, {"GEMINI_API_KEY": "leaked-env-key"}):
            audio = Audio.of("Hello", config=ai_config).provider("gemini")
            provider = audio._resolve_provider()
            model = audio._resolve_model()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertIsNone(provider._api_key)
        self.assertEqual(provider._base_url, "https://proxy.example/v1")
        self.assertEqual(model, "tts-1")

    def test_configured_builtin_without_default_audio_falls_back_to_builtin_model(self):
        from fastapi_startkit.ai import AIConfig, GoogleConfig, OpenAICompatibleConfig

        ai_config = AIConfig(
            providers={
                "google": GoogleConfig(key="g-key", models={}),
                "elevenlabs": OpenAICompatibleConfig(key="k", url="https://proxy.example/v1"),
            }
        )

        self.assertEqual(
            Audio.of("Hello", config=ai_config).provider("google")._resolve_model(),
            "gemini-2.5-flash-preview-tts",
        )
        self.assertEqual(
            Audio.of("Hello", config=ai_config).provider("elevenlabs")._resolve_model(),
            "tts-1",
        )

    async def test_booted_application_openrouter_generate_and_store(self):
        from dataclasses import dataclass
        from pathlib import Path
        import tempfile

        from fastapi_startkit.ai import AIConfig as BaseAIConfig, AIProvider
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory
        from fastapi_startkit.application import Application
        from fastapi_startkit.container.container import Container

        original = Container._instance
        self.addCleanup(setattr, Container, "_instance", original)

        @dataclass
        class CustomAIConfig(BaseAIConfig):
            default: str = "gemini"
            default_for_audio: str = "gemini"
            transcription_provider: str = "gemini"

        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.dict(
            os.environ,
            {
                "OPENROUTER_API_KEY": "or-booted-key",
                "GEMINI_API_KEY": "gem-booted-key",
            },
        ):
            Application(base_path=str(root), providers=[(AIProvider, CustomAIConfig())])

            default_audio = Audio.of("Hello")
            default_provider = default_audio._resolve_provider()
            self.assertIsInstance(default_provider, GoogleAudioFactory)
            self.assertEqual(default_provider._api_key, "gem-booted-key")
            self.assertEqual(default_audio._resolve_model(), "gemini-2.5-flash-preview-tts")

            mock_speech_response = MagicMock()
            mock_speech_response.read.return_value = _fake_audio_bytes()
            mock_client = MagicMock()
            mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
            mock_openai_mod = MagicMock()
            mock_openai_mod.AsyncOpenAI.return_value = mock_client

            with patch.dict("sys.modules", {"openai": mock_openai_mod}):
                audio = await (
                    Audio.of("Chapter one. The storm had passed by morning.")
                    .provider("openrouter")
                    .model("qwen/qwen-audio-3.1-tts-next")
                    .speed(0.9)
                    .generate()
                )
                saved = await audio.store()

        self.addCleanup(lambda: os.path.exists(saved) and os.remove(saved))
        self.assertTrue(os.path.exists(saved))
        with open(saved, "rb") as f:
            self.assertEqual(f.read(), _fake_audio_bytes())
        mock_openai_mod.AsyncOpenAI.assert_called_once_with(
            api_key="or-booted-key",
            base_url="https://openrouter.ai/api/v1",
        )
        mock_client.audio.speech.create.assert_awaited_once_with(
            model="qwen/qwen-audio-3.1-tts-next",
            voice="alloy",
            input="Chapter one. The storm had passed by morning.",
            speed=0.9,
            response_format="mp3",
        )
