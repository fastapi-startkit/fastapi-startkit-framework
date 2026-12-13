from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol, runtime_checkable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_startkit import Config, Depends
from fastapi_startkit.application import Application
from fastapi_startkit.support import Provider


@runtime_checkable
class WebhookSettings(Protocol):
    secret: str
    timeout: int


@dataclass
class WebhookConfig:
    secret: str = "s3"
    timeout: int = 10


class WebhookProvider(Provider):
    provider_key = "webhooks"

    def register(self) -> None:
        self.validate_config(WebhookSettings)


def boot(tmp_path: Path, config: object) -> Application:
    return Application(base_path=str(tmp_path), providers=[(WebhookProvider, config)])


def test_validate_config_binds_and_merges(tmp_path: Path):
    source = WebhookConfig()
    app = boot(tmp_path, source)

    assert app.make(WebhookSettings) is source
    assert app.make(WebhookConfig) is source
    assert Config.get("webhooks.timeout") == 10


def test_validate_config_returns_validated_config(tmp_path: Path):
    source = WebhookConfig()
    app = boot(tmp_path, source)
    provider = WebhookProvider(app, config=source)

    assert provider.validate_config(WebhookSettings) is source


def test_validate_config_rejects_non_conforming(tmp_path: Path):
    @dataclass
    class Partial:
        secret: str = "x"

    with pytest.raises(TypeError, match="WebhookProvider requires WebhookSettings; missing attributes: timeout"):
        boot(tmp_path, Partial())


def test_validate_config_rejects_missing_config(tmp_path: Path):
    with pytest.raises(TypeError, match="secret, timeout"):
        Application(base_path=str(tmp_path), providers=[WebhookProvider])


def test_depends_returns_config_values_outside_routes(tmp_path: Path):
    boot(tmp_path, WebhookConfig(timeout=7))
    settings = Depends(WebhookSettings)

    assert settings.timeout == 7
    assert settings.secret == "s3"


def test_depends_works_as_route_dependency(tmp_path: Path):
    source = WebhookConfig(timeout=3)
    boot(tmp_path, source)
    api = FastAPI()

    @api.get("/settings")
    def show(config: WebhookSettings = Depends(WebhookSettings)):
        assert config is source
        return {"timeout": config.timeout}

    assert TestClient(api).get("/settings").json() == {"timeout": 3}


def test_depends_returns_instance_without_fastapi(tmp_path: Path, monkeypatch):
    from fastapi_startkit.configuration import depends

    source = WebhookConfig()
    boot(tmp_path, source)
    monkeypatch.setattr(depends, "_dependency_marker", lambda: (_ for _ in ()).throw(ImportError()))

    assert depends.Depends(WebhookSettings) is source


class PlainWebhookConfig:
    secret = "plain"
    timeout = 5


@pytest.mark.parametrize(
    "source", [PlainWebhookConfig(), SimpleNamespace(secret="plain", timeout=5)], ids=["plain-class", "namespace"]
)
def test_validate_config_merges_non_dataclass_config(tmp_path: Path, source: object):
    app = boot(tmp_path, source)

    assert app.make(WebhookSettings) is source
    assert Config.get("webhooks.secret") == "plain"
    assert Config.get("webhooks.timeout") == 5
