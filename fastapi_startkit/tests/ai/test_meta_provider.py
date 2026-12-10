import base64
import sys
from types import ModuleType
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import BaseModel

from fastapi_startkit.ai import AIConfig, Agent, Document, Image, ImageResponse, MetaConfig
from fastapi_startkit.ai.ai import Ai
from fastapi_startkit.ai.image_factory import MetaImageFactory, OpenAIImageFactory
from fastapi_startkit.ai.lab import Lab, LabConfig
from fastapi_startkit.application import app


class StructuredReply(BaseModel):
    answer: str


class ToolAndSchemaAgent(Agent):
    provider = "meta"
    max_tokens = None
    timeout = None

    def tools(self):
        return [lambda query: query]

    def schema(self):
        return StructuredReply


@pytest.fixture
def meta_ai_config(monkeypatch):
    monkeypatch.setenv("META_API_KEY", "meta-test-key")
    monkeypatch.delenv("META_BASE_URL", raising=False)
    monkeypatch.delenv("AI_DEFAULT_IMAGE_PROVIDER", raising=False)
    config = AIConfig()
    app().make("config").set("ai", config)
    return config


@pytest.fixture
def init_chat_model():
    chat_model = MagicMock()
    chat_model.bind_tools.return_value = chat_model
    chat_model.with_structured_output.return_value = chat_model
    factory = MagicMock(return_value=chat_model)
    module = ModuleType("langchain.chat_models")
    module.init_chat_model = factory  # type: ignore[attr-defined]
    with patch.dict(sys.modules, {"langchain.chat_models": module}):
        yield factory, chat_model


def _openai_module(client: MagicMock) -> MagicMock:
    module = MagicMock()
    module.AsyncOpenAI.return_value = client
    return module


def _b64_image_response(data: bytes) -> MagicMock:
    response = MagicMock()
    response.data = [MagicMock(b64_json=base64.b64encode(data).decode("ascii"))]
    return response


def test_meta_config_defaults(monkeypatch):
    monkeypatch.delenv("META_API_KEY", raising=False)
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    monkeypatch.delenv("META_BASE_URL", raising=False)

    cfg = MetaConfig()

    assert cfg.driver == "openai-compatible"
    assert cfg.key == ""
    assert cfg.url == "https://api.meta.ai/v1"
    assert cfg.models == {
        "default": "muse-spark-1.3",
        "default_image": "muse-image-1.0",
        "default_transcribe": "muse-voice-transcribe-1.0",
    }


def test_meta_config_key_precedence_and_string_preservation(monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "model-fallback-key")
    monkeypatch.delenv("META_API_KEY", raising=False)
    assert MetaConfig().key == "model-fallback-key"

    monkeypatch.setenv("META_API_KEY", "meta-primary-key")
    assert MetaConfig().key == "meta-primary-key"

    monkeypatch.setenv("META_API_KEY", "12345")
    assert MetaConfig().key == "12345"


def test_meta_config_base_url_override_and_aiconfig_registration(monkeypatch):
    monkeypatch.setenv("META_BASE_URL", "https://meta-proxy.example/v1")

    ai_config = AIConfig()

    assert "meta" in ai_config.providers
    assert isinstance(ai_config.providers["meta"], MetaConfig)
    assert ai_config.providers["meta"].url == "https://meta-proxy.example/v1"


def test_meta_resolves_through_openai_compatible_driver(meta_ai_config):
    resolved = LabConfig.resolve("meta")

    assert resolved == LabConfig("meta", Lab.OPENAI_COMPATIBLE)
    assert Lab.get_provider("meta") is Lab.OPENAI_COMPATIBLE
    assert Lab.get_model_url("meta") == "openai:muse-spark-1.3"


def test_ai_build_for_meta_default_model(meta_ai_config, init_chat_model):
    factory, _ = init_chat_model
    agent = Agent()
    agent.provider = "meta"
    agent.max_tokens = None
    agent.timeout = None

    Ai().build(agent)

    factory.assert_called_once_with(
        "muse-spark-1.3",
        model_provider="openai",
        api_key="meta-test-key",
        base_url="https://api.meta.ai/v1",
    )


@pytest.mark.parametrize(
    "model_name",
    [
        "muse-wonder-1.0",
        "muse-spark-1.1",
        "muse-spark-1.2",
        "muse-spark-1.3",
        "muse-ember-1.0",
        "muse-ember-1.1",
    ],
)
def test_ai_build_for_meta_model_overrides(meta_ai_config, init_chat_model, model_name):
    factory, _ = init_chat_model
    agent = Agent()
    agent.provider = "meta"
    agent.max_tokens = None
    agent.timeout = None

    Ai().build(agent, model=model_name)

    factory.assert_called_once_with(
        model_name,
        model_provider="openai",
        api_key="meta-test-key",
        base_url="https://api.meta.ai/v1",
    )


def test_ai_build_for_meta_binds_tools_and_structured_output(meta_ai_config, init_chat_model):
    factory, chat_model = init_chat_model
    agent = ToolAndSchemaAgent()

    built = Ai().build(agent)

    assert built is chat_model
    factory.assert_called_once_with(
        "muse-spark-1.3",
        model_provider="openai",
        api_key="meta-test-key",
        base_url="https://api.meta.ai/v1",
    )
    chat_model.bind_tools.assert_called_once()
    chat_model.with_structured_output.assert_called_once_with(StructuredReply, include_raw=True)


async def test_meta_image_factory_generate_calls_async_openai_and_decodes_b64():
    client = MagicMock()
    client.images.generate = AsyncMock(return_value=_b64_image_response(b"meta-png-bytes"))
    openai_mod = _openai_module(client)

    with patch.dict("sys.modules", {"openai": openai_mod}):
        result = await MetaImageFactory(
            api_key="meta-k",
            base_url="https://api.meta.ai/v1",
        ).generate("A neon skyline", "1024x1024", "muse-image-1.0", "standard")

    assert result == b"meta-png-bytes"
    openai_mod.AsyncOpenAI.assert_called_once_with(api_key="meta-k", base_url="https://api.meta.ai/v1")
    client.images.generate.assert_awaited_once_with(
        model="muse-image-1.0",
        prompt="A neon skyline",
        size="1024x1024",
        n=1,
        response_format="b64_json",
    )


async def test_meta_image_factory_edit_posts_json_data_uri_payload():
    source_bytes = b"\x89PNG-source"
    edited_bytes = b"\x89PNG-edited"
    expected_uri = f"data:image/png;base64,{base64.b64encode(source_bytes).decode('ascii')}"

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"data": [{"b64_json": base64.b64encode(edited_bytes).decode("ascii")}]}

    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch("httpx.AsyncClient", return_value=mock_client):
        result = await MetaImageFactory(
            api_key="meta-k",
            base_url="https://api.meta.ai/v1/",
        ).edit("Add snow", source_bytes, "1024x1024")

    assert result == edited_bytes
    mock_response.raise_for_status.assert_called_once()
    mock_client.post.assert_awaited_once_with(
        "https://api.meta.ai/v1/images/edits",
        headers={"Authorization": "Bearer meta-k"},
        json={
            "model": "muse-image-1.0",
            "prompt": "Add snow",
            "images": [{"image_url": expected_uri}],
            "n": 1,
        },
    )


async def test_image_uses_meta_when_default_image_provider_env_is_meta(monkeypatch):
    monkeypatch.setenv("AI_DEFAULT_IMAGE_PROVIDER", "meta")
    monkeypatch.setenv("META_API_KEY", "meta-env-key")
    monkeypatch.delenv("META_BASE_URL", raising=False)
    app().make("config").set("ai", AIConfig())

    builder = Image.of("A forest at dawn")
    resolved = builder._resolve_provider()
    assert isinstance(resolved, MetaImageFactory)

    client = MagicMock()
    client.images.generate = AsyncMock(return_value=_b64_image_response(b"forest-png"))
    openai_mod = _openai_module(client)

    with patch.dict("sys.modules", {"openai": openai_mod}):
        result = await builder.generate()

    assert isinstance(result, ImageResponse)
    assert result.data == b"forest-png"
    assert client.images.generate.call_args.kwargs["model"] == "muse-image-1.0"
    openai_mod.AsyncOpenAI.assert_called_once_with(
        api_key="meta-env-key",
        base_url="https://api.meta.ai/v1",
    )


async def test_image_provider_override_selects_meta_and_supports_model_override(meta_ai_config):
    client = MagicMock()
    client.images.generate = AsyncMock(return_value=_b64_image_response(b"override-png"))
    openai_mod = _openai_module(client)

    with patch.dict("sys.modules", {"openai": openai_mod}):
        await Image.of("A mountain").provider("meta").generate()

    assert client.images.generate.call_args.kwargs["model"] == "muse-image-1.0"

    client.images.generate.reset_mock()
    with patch.dict("sys.modules", {"openai": openai_mod}):
        await Image.of("A mountain").provider("meta").model("muse-image-2.0").generate()

    assert client.images.generate.call_args.kwargs["model"] == "muse-image-2.0"


async def test_image_provider_meta_with_attachment_calls_edit(meta_ai_config):
    doc = Document(content=b"orig", name="photo.png")
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"data": [{"b64_json": base64.b64encode(b"edited").decode("ascii")}]}
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch("httpx.AsyncClient", return_value=mock_client):
        result = await Image.of("Make brighter").provider("meta").attachments([doc]).generate()

    assert result.data == b"edited"
    assert mock_client.post.call_args.kwargs["json"]["model"] == "muse-image-1.0"


async def test_image_openai_default_remains_backwards_compatible(meta_ai_config):
    builder = Image.of("A classic sunset")
    assert isinstance(builder._resolve_provider(), OpenAIImageFactory)

    client = MagicMock()
    client.images.generate = AsyncMock(return_value=_b64_image_response(b"openai-png"))
    openai_mod = _openai_module(client)

    with patch.dict("sys.modules", {"openai": openai_mod}):
        result = await builder.generate()

    assert result.data == b"openai-png"
    assert client.images.generate.call_args.kwargs["model"] == "dall-e-3"


def test_image_resolve_model_prefers_explicit_model_override(meta_ai_config):
    assert Image.of("test").provider("meta").model("custom-muse")._resolve_model() == "custom-muse"
    assert Image.of("test").provider("openai").model("gpt-image-1")._resolve_model() == "gpt-image-1"


@pytest.mark.parametrize(
    ("provider_name", "custom_model"),
    [
        ("meta", "muse-image-custom"),
        ("openai", "gpt-image-1"),
        ("google", "imagen-4.0-generate-001"),
    ],
)
def test_image_resolve_model_uses_booted_config_default_image(meta_ai_config, provider_name, custom_model):
    meta_ai_config.providers[provider_name].models["default_image"] = custom_model
    app().make("config").set("ai", meta_ai_config)

    assert Image.of("test").provider(provider_name)._resolve_model() == custom_model


@pytest.mark.parametrize(
    ("provider_name", "expected_model"),
    [
        ("meta", "muse-image-1.0"),
        ("google", "imagen-3.0-generate-002"),
        ("openai", "dall-e-3"),
    ],
)
def test_image_resolve_model_falls_back_to_aiconfig_when_unbooted(provider_name, expected_model):
    with patch("fastapi_startkit.ai.image.Config") as mock_config:
        mock_config.get.return_value = None
        assert Image.of("test").provider(provider_name)._resolve_model() == expected_model

    with patch("fastapi_startkit.ai.image.Config") as mock_config:
        mock_config.get.side_effect = RuntimeError("not booted")
        assert Image.of("test").provider(provider_name)._resolve_model() == expected_model


@pytest.mark.parametrize(
    ("provider_name", "expected_model"),
    [
        ("meta", "muse-image-1.0"),
        ("google", "imagen-3.0-generate-002"),
        ("openai", "dall-e-3"),
    ],
)
def test_image_resolve_model_falls_back_to_aiconfig_when_provider_missing_default_image(
    meta_ai_config, provider_name, expected_model
):
    meta_ai_config.providers[provider_name].models.pop("default_image", None)
    app().make("config").set("ai", meta_ai_config)

    assert Image.of("test").provider(provider_name)._resolve_model() == expected_model


@pytest.mark.parametrize("provider_name", ["stability", "anthropic"])
def test_image_resolve_model_returns_empty_for_provider_without_default_image(meta_ai_config, provider_name):
    assert Image.of("test").provider(provider_name)._resolve_model() == ""


async def test_image_provider_meta_explicit_model_flows_to_edit(meta_ai_config):
    doc = Document(content=b"orig", name="photo.png")
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"data": [{"b64_json": base64.b64encode(b"edited").decode("ascii")}]}
    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=False)
    mock_client.post = AsyncMock(return_value=mock_response)

    with patch("httpx.AsyncClient", return_value=mock_client):
        result = await Image.of("Make brighter").provider("meta").model("muse-image-2.0").attachments([doc]).generate()

    assert result.data == b"edited"
    assert mock_client.post.call_args.kwargs["json"]["model"] == "muse-image-2.0"


async def test_image_accepts_explicit_ai_config_without_config_facade():
    ai_config = AIConfig(
        default_image="meta",
        providers={
            "meta": MetaConfig(
                key="direct-meta-key",
                url="https://direct.meta.example/v1",
                models={"default_image": "muse-image-direct"},
            )
        },
    )
    client = MagicMock()
    client.images.generate = AsyncMock(return_value=_b64_image_response(b"direct-png"))
    openai_mod = _openai_module(client)

    with (
        patch("fastapi_startkit.ai.image.Config", None),
        patch.dict("sys.modules", {"openai": openai_mod}),
    ):
        result = await Image.of("Direct config", config=ai_config).generate()

    assert result.data == b"direct-png"
    openai_mod.AsyncOpenAI.assert_called_once_with(
        api_key="direct-meta-key",
        base_url="https://direct.meta.example/v1",
    )
    assert client.images.generate.call_args.kwargs["model"] == "muse-image-direct"
