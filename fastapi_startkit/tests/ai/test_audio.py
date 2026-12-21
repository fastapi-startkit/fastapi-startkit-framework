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

    def test_default_voice_is_none(self):
        self.assertIsNone(Audio.of("Hello")._voice)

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
    def setUp(self):
        from fastapi_startkit.ai import AIConfig
        from fastapi_startkit.application import app

        app().make("config").set("ai", AIConfig())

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


def _mock_genai_aio(response: MagicMock):
    mock_types = MagicMock()
    mock_aclient = MagicMock()
    mock_aclient.models.generate_content = AsyncMock(return_value=response)
    mock_aio = MagicMock()
    mock_aio.__aenter__ = AsyncMock(return_value=mock_aclient)
    mock_aio.__aexit__ = AsyncMock(return_value=None)
    mock_client = MagicMock(aio=mock_aio)
    mock_genai = MagicMock(types=mock_types)
    mock_genai.Client.return_value = mock_client
    mock_google = MagicMock(genai=mock_genai)
    modules = {"google": mock_google, "google.genai": mock_genai, "google.genai.types": mock_types}
    return modules, mock_genai, mock_types, mock_aclient


class TestGoogleAudioFactory(IsolatedAsyncioTestCase):
    async def test_synthesize_returns_wav_bytes(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        fake_pcm = b"\x00\x01" * 100

        mock_part = MagicMock()
        mock_part.inline_data.data = fake_pcm
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock()
        mock_response.candidates = [mock_candidate]

        modules, _, _, mock_aclient = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")

        with patch.dict("sys.modules", modules):
            result = await provider.synthesize("Hello world", "nova", "gemini-2.5-flash-preview-tts", 1.0, "mp3")

        self.assertEqual(result[:4], b"RIFF")
        self.assertEqual(result[8:12], b"WAVE")
        mock_aclient.models.generate_content.assert_awaited_once()

    async def test_synthesize_skips_non_audio_parts(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        fake_pcm = b"\x00\x01" * 100
        text_part = MagicMock(inline_data=None)
        audio_part = MagicMock()
        audio_part.inline_data.data = fake_pcm
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [text_part, audio_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, _, _ = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            result = await provider.synthesize("Hello world", None, "gemini-2.5-flash-preview-tts", 1.0, "mp3")

        self.assertEqual(result[:4], b"RIFF")
        self.assertEqual(result[8:12], b"WAVE")

    async def test_synthesize_raises_when_no_audio_part_returned(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        mock_candidate = MagicMock()
        mock_candidate.content.parts = [MagicMock(inline_data=None)]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, _, _ = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with (
            patch.dict("sys.modules", modules),
            self.assertRaisesRegex(RuntimeError, "returned no audio data"),
        ):
            await provider.synthesize("Hello world", None, "gemini-2.5-flash-preview-tts", 1.0, "mp3")

    async def test_synthesize_uses_v1beta_and_native_async_client(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        mock_part = MagicMock()
        mock_part.inline_data.data = b"\x00\x01" * 16
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, mock_genai, mock_types, mock_aclient = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            await provider.synthesize("Hello world", "nova", "gemini-2.5-flash-preview-tts", 1.0, "mp3")

        mock_types.HttpOptions.assert_called_once_with(api_version="v1beta")
        mock_genai.Client.assert_called_once_with(
            api_key="test-key",
            http_options=mock_types.HttpOptions.return_value,
        )
        mock_aclient.models.generate_content.assert_awaited_once()

    async def test_synthesize_supports_language_and_instructions_on_gemini_3(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        mock_part = MagicMock()
        mock_part.inline_data.data = b"\x00\x01" * 16
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, mock_types, mock_aclient = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            await provider.synthesize(
                "Bonjour !",
                "Kore",
                "gemini-3.8-flash-tts",
                1.0,
                "mp3",
                language="fr",
                instructions="Speak warmly in Parisian French.",
            )

        mock_types.SpeechConfig.assert_called_once_with(
            voice_config=mock_types.VoiceConfig.return_value,
            language_code="fr",
        )
        mock_types.SpeechMetadata.assert_called_once_with(style="Speak warmly in Parisian French.")
        self.assertEqual(mock_aclient.models.generate_content.call_args.kwargs["model"], "gemini-3.8-flash-tts")
        self.assertEqual(
            mock_aclient.models.generate_content.call_args.kwargs["contents"],
            [mock_types.Content.return_value],
        )

    async def test_synthesize_supports_language_and_instructions_on_gemini_2_5(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        mock_part = MagicMock()
        mock_part.inline_data.data = b"\x00\x01" * 16
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, mock_types, mock_aclient = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            await provider.synthesize(
                "Bonjour !",
                "Kore",
                "gemini-2.5-flash-preview-tts",
                1.0,
                "mp3",
                language="fr",
                instructions="Speak warmly.",
            )

        mock_types.SpeechConfig.assert_called_once_with(
            voice_config=mock_types.VoiceConfig.return_value,
            language_code="fr",
        )
        mock_types.SpeechMetadata.assert_not_called()
        self.assertEqual(
            mock_aclient.models.generate_content.call_args.kwargs["contents"],
            "Speak warmly.\n\nBonjour !",
        )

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
        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory
        from fastapi_startkit.application import app

        ai_config = AIConfig(default_audio="google", providers={"google": GoogleConfig(key="gkey")})
        app().make("config").set("ai", ai_config)

        provider = Audio.of("test")._resolve_provider()

        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "gkey")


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
        from fastapi_startkit.ai import AIConfig, ElevenLabsConfig
        from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory
        from fastapi_startkit.application import app

        ai_config = AIConfig(default_audio="elevenlabs", providers={"elevenlabs": ElevenLabsConfig(key="elkey")})
        app().make("config").set("ai", ai_config)

        provider = Audio.of("test")._resolve_provider()

        self.assertIsInstance(provider, ElevenLabsAudioFactory)
        self.assertEqual(provider._api_key, "elkey")


class TestOpenRouterAudio(IsolatedAsyncioTestCase):
    def setUp(self):
        from fastapi_startkit.ai import AIConfig
        from fastapi_startkit.application import app

        self._config_store = app().make("config")
        self._config_store.set("ai", AIConfig())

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

        self._config_store.set(
            "ai",
            AIConfig(
                default_audio="openai",
                providers={
                    "openrouter": OpenRouterConfig(
                        key="or-test-key",
                        url="https://openrouter.ai/api/v1",
                    )
                },
            ),
        )

        provider = Audio.of("Hello").provider("openrouter")._resolve_provider()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertEqual(provider._api_key, "or-test-key")
        self.assertEqual(provider._base_url, "https://openrouter.ai/api/v1")

    def test_default_audio_openrouter_without_provider_override(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        self._config_store.set(
            "ai",
            AIConfig(
                default_audio="openrouter",
                providers={
                    "openrouter": OpenRouterConfig(
                        key="or-default-key",
                        url="https://openrouter.ai/api/v1",
                    )
                },
            ),
        )

        provider = Audio.of("Hello")._resolve_provider()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertEqual(provider._api_key, "or-default-key")
        self.assertEqual(provider._base_url, "https://openrouter.ai/api/v1")

    async def test_generate_model_precedence(self):
        from fastapi_startkit.ai import AIConfig, OpenAIConfig, OpenRouterConfig

        self._config_store.set(
            "ai",
            AIConfig(
                default_audio="openai",
                providers={
                    "openai": OpenAIConfig(),
                    "openrouter": OpenRouterConfig(
                        key="or-key",
                        models={"default_audio": "openrouter/custom-tts"},
                    ),
                },
            ),
        )

        provider = _mock_provider()
        with patch.object(Audio, "_resolve_provider", return_value=provider):
            await Audio.of("Hi").provider("openrouter").model("qwen/qwen-audio-3.1-tts-next").generate()
            self.assertEqual(provider.synthesize.call_args[1]["model"], "qwen/qwen-audio-3.1-tts-next")

            await Audio.of("Hi").provider("openrouter").generate()
            self.assertEqual(provider.synthesize.call_args[1]["model"], "openrouter/custom-tts")

            await Audio.of("Hi").provider("openai").generate()
            self.assertEqual(provider.synthesize.call_args[1]["model"], "tts-1")

    async def test_generate_with_openrouter_and_explicit_model_and_speed(self):
        from fastapi_startkit.ai import AIConfig, OpenRouterConfig

        self._config_store.set(
            "ai",
            AIConfig(
                providers={
                    "openrouter": OpenRouterConfig(
                        key="or-live-key",
                        url="https://openrouter.ai/api/v1",
                    )
                }
            ),
        )
        mock_speech_response = MagicMock()
        mock_speech_response.read.return_value = _fake_audio_bytes()
        mock_client = MagicMock()
        mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
        mock_openai_mod = MagicMock()
        mock_openai_mod.omit = object()
        mock_openai_mod.AsyncOpenAI.return_value = mock_client

        with patch.dict("sys.modules", {"openai": mock_openai_mod}):
            audio = await (
                Audio.of("Chapter one. The storm had passed by morning.")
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
            voice=mock_openai_mod.omit,
            input="Chapter one. The storm had passed by morning.",
            speed=0.9,
            response_format="mp3",
        )

    def test_unknown_provider_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, "unknown"):
            Audio.of("Hello").provider("unknown")._resolve_provider()

    def test_unsupported_audio_driver_raises_clear_error(self):
        with self.assertRaisesRegex(ValueError, "openrouter"):
            Audio.of("Hello").provider("anthropic")._resolve_provider()

    def test_default_for_audio_overrides_inherited_default_audio(self):
        from dataclasses import dataclass

        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        @dataclass
        class CustomAIConfig(AIConfig):
            default: str = "google"
            default_for_audio: str = "google"

        self._config_store.set("ai", CustomAIConfig(providers={"google": GoogleConfig(key="g-key")}))

        provider = Audio.of("Hello")._resolve_provider()
        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "g-key")

    def test_default_fallback_when_default_audio_is_empty(self):
        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        self._config_store.set(
            "ai",
            AIConfig(
                default="google",
                default_audio="",
                providers={"google": GoogleConfig(key="g-fallback-key")},
            ),
        )

        provider = Audio.of("Hello")._resolve_provider()
        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "g-fallback-key")

    def test_custom_provider_name_resolves_through_driver(self):
        from fastapi_startkit.ai import AIConfig, GoogleConfig, OpenAICompatibleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory, OpenAIAudioFactory

        self._config_store.set(
            "ai",
            AIConfig(
                default_audio="gemini",
                providers={
                    "gemini": GoogleConfig(key="gem-key"),
                    "my-tts": OpenAICompatibleConfig(key="tts-key", url="https://tts.example/v1"),
                },
            ),
        )

        gem_provider = Audio.of("Hello")._resolve_provider()
        self.assertIsInstance(gem_provider, GoogleAudioFactory)
        self.assertEqual(gem_provider._api_key, "gem-key")

        custom_provider = Audio.of("Hello").provider("my-tts")._resolve_provider()
        self.assertIsInstance(custom_provider, OpenAIAudioFactory)
        self.assertEqual(custom_provider._api_key, "tts-key")
        self.assertEqual(custom_provider._base_url, "https://tts.example/v1")

    async def test_gemini_alias_resolves_to_google_factory_and_model(self):
        from dataclasses import dataclass

        from fastapi_startkit.ai import AIConfig, GoogleConfig
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        @dataclass
        class CustomAIConfig(AIConfig):
            default: str = "gemini"
            default_for_audio: str = "gemini"

        self._config_store.set("ai", CustomAIConfig(providers={"google": GoogleConfig(key="g-env-key")}))

        audio = Audio.of("Hello")
        provider = audio._resolve_provider()
        self.assertIsInstance(provider, GoogleAudioFactory)
        self.assertEqual(provider._api_key, "g-env-key")
        self.assertEqual(GoogleConfig().models["default_audio"], "gemini-2.5-flash-preview-tts")

        mock_provider = _mock_provider()
        with patch.object(Audio, "_resolve_provider", return_value=mock_provider):
            await audio.generate()
        self.assertEqual(mock_provider.synthesize.call_args[1]["model"], "gemini-2.5-flash-preview-tts")

    async def test_explicit_gemini_custom_driver_does_not_inherit_google_defaults(self):
        from fastapi_startkit.ai import AIConfig, OpenAICompatibleConfig
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        self._config_store.set(
            "ai",
            AIConfig(
                providers={
                    "gemini": OpenAICompatibleConfig(key="", url="https://proxy.example/v1"),
                }
            ),
        )

        mock_provider = _mock_provider()
        with patch.dict(os.environ, {"GEMINI_API_KEY": "leaked-env-key"}):
            audio = Audio.of("Hello").provider("gemini")
            provider = audio._resolve_provider()
            with patch.object(Audio, "_resolve_provider", return_value=mock_provider):
                await audio.generate()

        self.assertIsInstance(provider, OpenAIAudioFactory)
        self.assertIsNone(provider._api_key)
        self.assertEqual(provider._base_url, "https://proxy.example/v1")
        self.assertIsNone(mock_provider.synthesize.call_args[1]["model"])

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

            mock_speech_response = MagicMock()
            mock_speech_response.read.return_value = _fake_audio_bytes()
            mock_client = MagicMock()
            mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
            mock_openai_mod = MagicMock()
            mock_openai_mod.omit = object()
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
            voice=mock_openai_mod.omit,
            input="Chapter one. The storm had passed by morning.",
            speed=0.9,
            response_format="mp3",
        )

    async def test_openrouter_works_when_app_ai_config_omits_openrouter_provider(self):
        from fastapi_startkit.ai import AIConfig, GoogleConfig

        self._config_store.set(
            "ai",
            AIConfig(
                default="gemini",
                default_audio="gemini",
                providers={"google": GoogleConfig(key="g-key")},
            ),
        )
        mock_speech_response = MagicMock()
        mock_speech_response.read.return_value = _fake_audio_bytes()
        mock_client = MagicMock()
        mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
        mock_openai_mod = MagicMock()
        mock_openai_mod.omit = object()
        mock_openai_mod.AsyncOpenAI.return_value = mock_client

        with (
            patch.dict(os.environ, {"OPENROUTER_API_KEY": "or-fallback-key"}),
            patch.dict("sys.modules", {"openai": mock_openai_mod}),
        ):
            audio = await (
                Audio.of("Chapter one. The storm had passed by morning.")
                .provider("openrouter")
                .model("qwen/qwen-audio-3.1-tts-next")
                .speed(0.9)
                .generate()
            )

        self.assertEqual(audio.data, _fake_audio_bytes())
        mock_openai_mod.AsyncOpenAI.assert_called_once_with(
            api_key="or-fallback-key",
            base_url="https://openrouter.ai/api/v1",
        )
        mock_client.audio.speech.create.assert_awaited_once_with(
            model="qwen/qwen-audio-3.1-tts-next",
            voice=mock_openai_mod.omit,
            input="Chapter one. The storm had passed by morning.",
            speed=0.9,
            response_format="mp3",
        )


class TestAudioConversation(IsolatedAsyncioTestCase):
    def setUp(self):
        from fastapi_startkit.ai import AIConfig
        from fastapi_startkit.application import app

        self._config_store = app().make("config")
        self._original_ai = self._config_store.get("ai")
        self._config_store.set("ai", AIConfig())

    def tearDown(self):
        if self._original_ai is not None:
            self._config_store.set("ai", self._original_ai)

    def test_fluent_builder_records_configuration_and_lines(self):
        from fastapi_startkit.ai import AudioConversation, ConversationLine

        builder = (
            Audio.conversation()
            .model("gemini-3.8-flash-tts")
            .provider("google")
            .language("fr")
            .instructions("Natural French conversation.")
            .speaker("alice", voice="Kore")
            .speaker("bob", voice="Puck")
            .say("alice", "Tu fais quoi ce week-end ?", style="curious")
            .say("bob", "Je pense aller faire une randonnée.", style="relaxed")
            .speed(0.95)
            .format("wav")
        )

        self.assertIsInstance(builder, AudioConversation)
        self.assertEqual(builder._model, "gemini-3.8-flash-tts")
        self.assertEqual(builder._provider, "google")
        self.assertEqual(builder._language, "fr")
        self.assertEqual(builder._instructions, "Natural French conversation.")
        self.assertEqual(builder._speakers, {"alice": "Kore", "bob": "Puck"})
        self.assertEqual(
            builder._lines,
            [
                ConversationLine(speaker="alice", text="Tu fais quoi ce week-end ?", style="curious"),
                ConversationLine(speaker="bob", text="Je pense aller faire une randonnée.", style="relaxed"),
            ],
        )
        self.assertEqual(builder._speed, 0.95)
        self.assertEqual(builder._response_format, "wav")

    def test_speaker_validates_name_and_voice(self):
        with self.assertRaisesRegex(ValueError, "Speaker name"):
            Audio.conversation().speaker("  ", voice="Kore")
        with self.assertRaisesRegex(ValueError, "Speaker voice"):
            Audio.conversation().speaker("alice", voice="")
        with self.assertRaisesRegex(ValueError, "already registered"):
            Audio.conversation().speaker("alice", voice="Kore").speaker("alice", voice="Puck")

    async def test_single_speaker_audio_forwards_language_and_instructions(self):
        fake_provider = MagicMock()
        fake_provider.synthesize = AsyncMock(return_value=_fake_audio_bytes())

        builder = (
            Audio.of("Bonjour !")
            .model("gemini-3.8-flash-tts")
            .language("fr")
            .instructions("Speak cheerfully in French.")
            .provider("google")
        )
        with patch.object(builder, "_resolve_provider", return_value=fake_provider):
            audio = await builder.generate()

        self.assertIsInstance(audio, AudioResponse)
        fake_provider.synthesize.assert_awaited_once_with(
            text="Bonjour !",
            voice=None,
            model="gemini-3.8-flash-tts",
            speed=1.0,
            fmt="mp3",
            language="fr",
            instructions="Speak cheerfully in French.",
        )

    async def test_single_speaker_audio_keeps_5_param_custom_factory_compatible(self):
        from fastapi_startkit.ai.audio_factory import AudioFactory

        received: dict[str, object] = {}

        class LegacyAudioFactory(AudioFactory):
            async def synthesize(self, text: str, voice: str | None, model: str, speed: float, fmt: str) -> bytes:
                received.update(text=text, voice=voice, model=model, speed=speed, fmt=fmt)
                return _fake_audio_bytes()

        builder = Audio.of("Hello legacy factory")
        with patch.object(builder, "_resolve_provider", return_value=LegacyAudioFactory()):
            audio = await builder.generate()

        self.assertEqual(audio.data, _fake_audio_bytes())
        self.assertEqual(
            received,
            {"text": "Hello legacy factory", "voice": None, "model": "tts-1", "speed": 1.0, "fmt": "mp3"},
        )

    def test_response_format_validates_and_normalizes(self):
        self.assertEqual(Audio.of("Hi").response_format(" PCM ")._response_format, "pcm")
        self.assertEqual(Audio.conversation().response_format("WAV")._response_format, "wav")
        with self.assertRaisesRegex(ValueError, "response format"):
            Audio.of("Hi").response_format("  ")
        with self.assertRaisesRegex(ValueError, "response format"):
            Audio.conversation().response_format("")

    async def test_google_returns_raw_pcm_when_response_format_is_pcm(self):
        from fastapi_startkit.ai import ConversationLine
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        fake_pcm = b"\x01\x02\x03\x04" * 16
        mock_part = MagicMock()
        mock_part.inline_data.data = fake_pcm
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, _, _ = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            single = await provider.synthesize("Bonjour !", "Kore", "gemini-3.8-flash-tts", 1.0, "pcm")
            conv = await provider.synthesize_conversation(
                speakers={"alice": "Kore", "bob": "Puck"},
                lines=[ConversationLine(speaker="alice", text="Bonjour !")],
                model="gemini-3.8-flash-tts",
                speed=1.0,
                fmt="pcm",
            )

        self.assertEqual(single, fake_pcm)
        self.assertEqual(conv, fake_pcm)
        self.assertNotEqual(single[:4], b"RIFF")

    async def test_google_unwraps_wav_for_pcm_and_avoids_double_wrapping_wav(self):
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory, _pcm_to_wav

        fake_pcm = b"\x01\x02\x03\x04" * 16
        wav_payload = _pcm_to_wav(fake_pcm)
        mock_part = MagicMock()
        mock_part.inline_data.data = wav_payload
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, _, _ = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            as_pcm = await provider.synthesize("Bonjour !", "Kore", "gemini-3.8-flash-tts", 1.0, "pcm")
            as_wav = await provider.synthesize("Bonjour !", "Kore", "gemini-3.8-flash-tts", 1.0, "wav")

        self.assertEqual(as_pcm, fake_pcm)
        self.assertEqual(as_wav, wav_payload)

    async def test_elevenlabs_maps_response_format_to_output_format(self):
        from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory

        mock_client = MagicMock()
        mock_client.text_to_speech.convert.return_value = iter([b"raw-pcm"])
        mock_elevenlabs_mod = MagicMock()
        mock_elevenlabs_mod.ElevenLabs.return_value = mock_client

        with patch.dict("sys.modules", {"elevenlabs": MagicMock(), "elevenlabs.client": mock_elevenlabs_mod}):
            result = await ElevenLabsAudioFactory(api_key="el-key").synthesize(
                "Hello", "nova", "eleven_multilingual_v2", 1.0, "pcm"
            )

        self.assertEqual(result, b"raw-pcm")
        self.assertEqual(mock_client.text_to_speech.convert.call_args.kwargs["output_format"], "pcm_24000")

    async def test_response_format_pcm_uses_pcm_extension_on_store(self):
        fake_provider = MagicMock()
        fake_provider.synthesize = AsyncMock(return_value=b"\x01\x02" * 16)

        builder = Audio.of("Bonjour !").response_format("pcm")
        with patch.object(builder, "_resolve_provider", return_value=fake_provider):
            audio = await builder.generate()

        with patch("fastapi_startkit.ai.audio.Storage", None):
            stored_path = await audio.store()

        self.assertTrue(stored_path.endswith(".pcm"))
        try:
            with open(stored_path, "rb") as file:
                self.assertEqual(file.read(), b"\x01\x02" * 16)
        finally:
            os.remove(stored_path)

    async def test_openai_single_speaker_forwards_instructions_when_set(self):
        from fastapi_startkit.ai.audio_factory import OpenAIAudioFactory

        mock_speech_response = MagicMock()
        mock_speech_response.read.return_value = _fake_audio_bytes()
        mock_client = MagicMock()
        mock_client.audio.speech.create = AsyncMock(return_value=mock_speech_response)
        mock_openai_mod = MagicMock()
        mock_openai_mod.AsyncOpenAI.return_value = mock_client

        with patch.dict("sys.modules", {"openai": mock_openai_mod}):
            result = await OpenAIAudioFactory(api_key="test-key").synthesize(
                "Bonjour !",
                "nova",
                "gpt-4o-mini-tts",
                1.0,
                "mp3",
                language="fr",
                instructions="Speak cheerfully.",
            )

        self.assertEqual(result, _fake_audio_bytes())
        mock_client.audio.speech.create.assert_awaited_once_with(
            model="gpt-4o-mini-tts",
            voice="nova",
            input="Bonjour !",
            speed=1.0,
            response_format="mp3",
            instructions="Speak cheerfully.",
        )

    async def test_conversation_response_can_be_stored(self):
        fake_provider = MagicMock()
        fake_provider.synthesize_conversation = AsyncMock(return_value=_fake_audio_bytes())

        builder = Audio.conversation().speaker("alice", voice="Kore").say("alice", "Bonjour !")
        with patch.object(builder, "_resolve_provider", return_value=fake_provider):
            audio = await builder.generate()

        with patch("fastapi_startkit.ai.audio.Storage", None):
            stored_path = await audio.store()

        self.assertTrue(os.path.exists(stored_path))
        try:
            with open(stored_path, "rb") as file:
                self.assertEqual(file.read(), _fake_audio_bytes())
        finally:
            os.remove(stored_path)

    def test_say_validates_speaker_and_text(self):
        with self.assertRaisesRegex(ValueError, "Speaker name"):
            Audio.conversation().say("", "Bonjour")
        with self.assertRaisesRegex(ValueError, "line text"):
            Audio.conversation().say("alice", "   ")

    async def test_generate_rejects_empty_conversation(self):
        with self.assertRaisesRegex(ValueError, "at least one line"):
            await Audio.conversation().speaker("alice", voice="Kore").generate()

    async def test_generate_rejects_unregistered_speaker(self):
        with self.assertRaisesRegex(ValueError, "Unknown speaker 'bob'"):
            await (
                Audio.conversation()
                .speaker("alice", voice="Kore")
                .say("alice", "Salut")
                .say("bob", "Bonjour")
                .generate()
            )

    async def test_generate_dispatches_to_provider_and_returns_audio_response(self):
        from fastapi_startkit.ai import ConversationLine

        fake_provider = MagicMock()
        fake_provider.synthesize_conversation = AsyncMock(return_value=_fake_audio_bytes())

        builder = (
            Audio.conversation()
            .model("gemini-3.8-flash-tts")
            .provider("google")
            .language("fr")
            .instructions("Natural French conversation.")
            .speaker("alice", voice="Kore")
            .speaker("bob", voice="Puck")
            .say("alice", "Tu fais quoi ce week-end ?", style="curious")
            .say("bob", "Je pense aller faire une randonnée.", style="relaxed")
        )

        with patch.object(builder, "_resolve_provider", return_value=fake_provider):
            audio = await builder.generate()

        self.assertIsInstance(audio, AudioResponse)
        self.assertEqual(audio.data, _fake_audio_bytes())
        fake_provider.synthesize_conversation.assert_awaited_once_with(
            speakers={"alice": "Kore", "bob": "Puck"},
            lines=[
                ConversationLine(speaker="alice", text="Tu fais quoi ce week-end ?", style="curious"),
                ConversationLine(speaker="bob", text="Je pense aller faire une randonnée.", style="relaxed"),
            ],
            model="gemini-3.8-flash-tts",
            speed=1.0,
            fmt="mp3",
            language="fr",
            instructions="Natural French conversation.",
        )

    async def test_openai_and_elevenlabs_factories_raise_not_implemented(self):
        from fastapi_startkit.ai import ConversationLine
        from fastapi_startkit.ai.audio_factory import ElevenLabsAudioFactory, OpenAIAudioFactory

        lines = [ConversationLine(speaker="alice", text="Hello")]
        with self.assertRaisesRegex(NotImplementedError, "OpenAIAudioFactory"):
            await OpenAIAudioFactory(api_key="test").synthesize_conversation(
                speakers={"alice": "nova"},
                lines=lines,
                model="tts-1",
                speed=1.0,
                fmt="mp3",
            )
        with self.assertRaisesRegex(NotImplementedError, "ElevenLabsAudioFactory"):
            await ElevenLabsAudioFactory(api_key="test").synthesize_conversation(
                speakers={"alice": "nova"},
                lines=lines,
                model="eleven_multilingual_v2",
                speed=1.0,
                fmt="mp3",
            )

    async def test_google_conversation_uses_speech_metadata_for_gemini_3(self):
        from fastapi_startkit.ai import ConversationLine
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        fake_pcm = b"\x00\x01" * 64
        mock_part = MagicMock()
        mock_part.inline_data.data = fake_pcm
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, mock_types, mock_aclient = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            result = await provider.synthesize_conversation(
                speakers={"alice": "Kore", "bob": "nova"},
                lines=[
                    ConversationLine(speaker="alice", text="Tu fais quoi ce week-end ?", style="curious"),
                    ConversationLine(speaker="bob", text="Je pense aller faire une randonnée.", style="relaxed"),
                ],
                model="gemini-3.8-flash-tts",
                speed=1.0,
                fmt="mp3",
                language="fr",
                instructions="Natural French conversation.",
            )

        self.assertEqual(result[:4], b"RIFF")
        self.assertEqual(result[8:12], b"WAVE")
        mock_types.HttpOptions.assert_called_once_with(api_version="v1beta")
        mock_types.PrebuiltVoiceConfig.assert_any_call(voice_name="Kore")
        mock_types.PrebuiltVoiceConfig.assert_any_call(voice_name="Aoede")
        mock_types.SpeechConfig.assert_called_once_with(
            language_code="fr",
            multi_speaker_voice_config=mock_types.MultiSpeakerVoiceConfig.return_value,
        )
        mock_types.SpeechMetadata.assert_any_call(
            speaker="alice",
            style="Natural French conversation. Tone: curious",
        )
        mock_types.SpeechMetadata.assert_any_call(
            speaker="bob",
            style="Natural French conversation. Tone: relaxed",
        )
        self.assertEqual(mock_aclient.models.generate_content.call_args.kwargs["model"], "gemini-3.8-flash-tts")
        self.assertEqual(
            mock_aclient.models.generate_content.call_args.kwargs["contents"],
            [mock_types.Content.return_value],
        )

    async def test_google_conversation_uses_transcript_prompt_for_gemini_2_5(self):
        from fastapi_startkit.ai import ConversationLine
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        fake_pcm = b"\x00\x01" * 64
        mock_part = MagicMock()
        mock_part.inline_data.data = fake_pcm
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, mock_types, mock_aclient = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            result = await provider.synthesize_conversation(
                speakers={"alice": "Kore", "bob": "Puck"},
                lines=[
                    ConversationLine(speaker="alice", text="Bonjour !", style="warm"),
                    ConversationLine(speaker="bob", text="Salut !"),
                ],
                model="gemini-2.5-flash-preview-tts",
                speed=1.0,
                fmt="mp3",
                language="fr",
                instructions="Friendly French greeting.",
            )

        self.assertEqual(result[:4], b"RIFF")
        self.assertEqual(
            mock_aclient.models.generate_content.call_args.kwargs["contents"],
            "Friendly French greeting.\n\nalice (warm): Bonjour !\nbob: Salut !",
        )
        mock_types.SpeechMetadata.assert_not_called()

    async def test_google_conversation_single_speaker_uses_voice_config(self):
        from fastapi_startkit.ai import ConversationLine
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        mock_part = MagicMock()
        mock_part.inline_data.data = b"\x00\x01" * 32
        mock_candidate = MagicMock()
        mock_candidate.content.parts = [mock_part]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, mock_types, _ = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with patch.dict("sys.modules", modules):
            await provider.synthesize_conversation(
                speakers={"alice": "Kore"},
                lines=[ConversationLine(speaker="alice", text="Bonjour !")],
                model="gemini-3.8-flash-tts",
                speed=1.0,
                fmt="mp3",
            )

        mock_types.SpeechConfig.assert_called_once_with(voice_config=mock_types.VoiceConfig.return_value)
        mock_types.MultiSpeakerVoiceConfig.assert_not_called()

    async def test_google_conversation_raises_when_no_audio_data_returned(self):
        from fastapi_startkit.ai import ConversationLine
        from fastapi_startkit.ai.audio_factory import GoogleAudioFactory

        mock_candidate = MagicMock()
        mock_candidate.content.parts = [MagicMock(inline_data=None)]
        mock_response = MagicMock(candidates=[mock_candidate])

        modules, _, _, _ = _mock_genai_aio(mock_response)
        provider = GoogleAudioFactory(api_key="test-key")
        with (
            patch.dict("sys.modules", modules),
            self.assertRaisesRegex(RuntimeError, "returned no audio data"),
        ):
            await provider.synthesize_conversation(
                speakers={"alice": "Kore", "bob": "Puck"},
                lines=[ConversationLine(speaker="alice", text="Bonjour !")],
                model="gemini-3.8-flash-tts",
                speed=1.0,
                fmt="mp3",
            )
