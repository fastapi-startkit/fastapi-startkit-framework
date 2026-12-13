from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, override, runtime_checkable

import pytest
from cleo.helpers import argument
from fastapi import Depends as FastAPIDepends
from fastapi import HTTPException, Request
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from fastapi_startkit import Config, Depends
from fastapi_startkit.application import Application, app as current_app
from fastapi_startkit.console import Command
from fastapi_startkit.console.install_command import InstallCommand, ProviderEntry
from fastapi_startkit.environment import env
from fastapi_startkit.fastapi import FastAPIProvider, Router
from fastapi_startkit.masoniteorm.config.database import DatabaseConfig
from fastapi_startkit.support import Provider


@runtime_checkable
class WebhookSettings(Protocol):
    secret: str
    timeout: int
    retries: int


@dataclass
class WebhookConfig:
    secret: str = env("WEBHOOK_SECRET", "top-secret")
    timeout: int = env("WEBHOOK_TIMEOUT", 10)
    retries: int = env("WEBHOOK_RETRIES", 3)


class WebhookManager:
    def __init__(self, settings: WebhookSettings) -> None:
        self.settings = settings
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def send(self, url: str, payload: dict[str, Any]) -> None:
        self.sent.append((url, payload))


class DeliveryFailed(Exception):
    def __init__(self, url: str, status: int) -> None:
        super().__init__(f"Delivery to {url} failed with status {status}")
        self.status = status


class WebhookTimeoutHeader:
    def __init__(self, app: ASGIApp, header: str = "x-webhook-timeout") -> None:
        self.app = app
        self.header = header.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        timeout = str(current_app().make("config").get("webhooks.timeout")).encode()

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [*message.get("headers", []), (self.header, timeout)]
            await send(message)

        await self.app(scope, receive, send_with_header)


class WebhookSendCommand(Command):
    name = "webhooks:send"
    description = "Send a test payload to a webhook URL"

    arguments = [
        argument("url", description="The URL to call"),
    ]

    @override
    def handle(self) -> int:
        manager = self.container.make("webhooks")
        settings = Depends(WebhookSettings)
        manager.send(self.argument("url"), {"event": "ping", "timeout": settings.timeout})
        self.line(f"Sent to <info>{self.argument('url')}</info>")
        return 0


def test_provider_config_hook_runs_before_register_and_boot(tmp_path: Path):
    order: list[str] = []

    class OrderedWebhookProvider(Provider):
        provider_key = "webhooks"

        @override
        def config(self) -> WebhookSettings:
            order.append("config")
            return self.validate_config(WebhookSettings, self._config)

        @override
        def register(self) -> None:
            order.append("register")
            settings = Depends(WebhookSettings)
            self.app.bind("webhooks", WebhookManager(settings))

        @override
        def boot(self) -> None:
            order.append("boot")

    source = WebhookConfig(timeout=15, retries=5)
    app = Application(base_path=tmp_path, providers=[(OrderedWebhookProvider, source)])

    assert order == ["config", "register", "boot"]
    assert app.make(WebhookSettings) is source
    assert app.make(WebhookConfig) is source
    assert Config.get("webhooks.timeout") == 15
    assert app.make("webhooks").settings.timeout == 15


def test_provider_with_non_callable_config_attribute_still_boots(tmp_path: Path):
    registered: list[WebhookConfig] = []

    class LegacyDataConfigProvider(Provider):
        def __init__(self, application: Application[Any], config: Any = None) -> None:
            super().__init__(application, config=config)
            self.config: Any = config

        @override
        def register(self) -> None:
            registered.append(self.config)

    source = WebhookConfig(timeout=42)
    Application(base_path=tmp_path, providers=[(LegacyDataConfigProvider, source)])
    assert registered == [source]


def test_validate_config_accepts_explicit_config_argument_and_rejects_none(tmp_path: Path):
    source = WebhookConfig(secret="override", timeout=20, retries=1)

    class ExplicitProvider(Provider):
        provider_key = "webhooks"

        @override
        def config(self) -> WebhookSettings:
            return self.validate_config(WebhookSettings, source)

    app = Application(base_path=tmp_path, providers=[ExplicitProvider])
    assert app.make(WebhookSettings) is source
    assert Config.get("webhooks.secret") == "override"

    class ExplicitNoneProvider(Provider):
        provider_key = "webhooks"

        @override
        def config(self) -> WebhookSettings:
            return self.validate_config(WebhookSettings, None)

    with pytest.raises(TypeError, match="missing attributes: secret, timeout, retries"):
        Application(base_path=tmp_path, providers=[(ExplicitNoneProvider, source)])


def test_unregistered_config_class_builds_from_env_defaults(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CUSTOM_ENABLED", "true")
    monkeypatch.setenv("CUSTOM_RATE", "2.5")

    @dataclass
    class CustomConfig:
        enabled: bool = env("CUSTOM_ENABLED", False)
        rate: float = env("CUSTOM_RATE", 1.0)
        mapping: dict[str, int] = field(default_factory=lambda: {"a": 1})

    Application(base_path=tmp_path)

    db_config = Depends(DatabaseConfig)
    assert db_config.default == "sqlite"
    assert "sqlite" in db_config.connections

    custom = Depends(CustomConfig)
    assert custom.enabled is True
    assert custom.rate == 2.5
    assert custom.mapping == {"a": 1}


def test_unregistered_protocol_raises_type_error(tmp_path: Path):
    Application(base_path=tmp_path)

    with pytest.raises(TypeError):
        Config.resolve(WebhookSettings)


def test_config_resolve_finds_config_bound_under_string_key(tmp_path: Path):
    app = Application(base_path=tmp_path)
    source = WebhookConfig(timeout=99)
    app.bind("custom_webhook_config", source)

    assert Config.resolve(WebhookConfig) is source


def test_package_development_end_to_end(tmp_path: Path):
    pkg_dir = tmp_path / "pkg"
    stubs = pkg_dir / "stubs"
    public = pkg_dir / "public"
    (stubs / "css").mkdir(parents=True)
    public.mkdir(parents=True)
    (stubs / "config.py.stub").write_text("WEBHOOK_CONFIG = True\n", encoding="utf-8")
    (stubs / "css" / "logo.bin").write_bytes(b"\x89PNG\r\n\x1a\n")
    (public / "dashboard.css").write_text("body { color: black; }", encoding="utf-8")

    reported: list[Exception] = []

    async def verify_signature(request: Request) -> None:
        if request.headers.get("x-webhook-signature") != Config.get("webhooks.secret"):
            raise HTTPException(status_code=401)

    async def receive(payload: dict[str, Any]):
        return {"received": True, "payload": payload}

    async def show_settings(config: WebhookSettings = Depends(WebhookSettings)):
        return {"timeout": config.timeout, "retries": config.retries}

    async def fail_delivery():
        raise DeliveryFailed("https://example.test/hook", 503)

    router = Router(prefix="/webhooks")
    router.post("/receive", receive)
    router.get("/settings", show_settings)
    router.get("/fail", fail_delivery)

    protected = Router(prefix="/webhooks/signed", dependencies=[FastAPIDepends(verify_signature)])
    protected.post("/receive", receive)

    def render_delivery_failed(request: Request, exc: DeliveryFailed) -> JSONResponse:
        return JSONResponse(
            {"error": "delivery_failed", "message": str(exc)},
            status_code=502,
        )

    class WebhookProvider(Provider):
        provider_key = "webhooks"

        @override
        def config(self) -> WebhookSettings:
            return self.validate_config(WebhookSettings, self._config)

        @override
        def register(self) -> None:
            settings = Depends(WebhookSettings)
            self.app.bind("webhooks", WebhookManager(settings))
            self.app.include_router(router.router)
            self.app.include_router(protected.router)

            exceptions = self.app.exception_manager
            exceptions.dont_report([DeliveryFailed])
            exceptions.register_report(DeliveryFailed, reported.append)
            exceptions.register_render(DeliveryFailed, render_delivery_failed)

        @override
        def boot(self) -> None:
            self.publishes(
                {
                    stubs / "config.py.stub": "config/webhooks.py",
                    stubs / "css" / "logo.bin": "resources/css/logo.bin",
                }
            )
            self.app.add_middleware(WebhookTimeoutHeader, header="x-webhook-timeout")
            self.app.fastapi.mount("/webhooks/assets", StaticFiles(directory=public), name="webhooks_assets")
            self.commands([WebhookSendCommand])

    app_dir = tmp_path / "app"
    app_dir.mkdir()
    app = Application(
        base_path=app_dir,
        providers=[
            FastAPIProvider,
            (WebhookProvider, WebhookConfig(secret="s3cr3t", timeout=12, retries=4)),
        ],
    )

    client = TestClient(app.fastapi, raise_server_exceptions=False)

    res = client.post("/webhooks/receive", json={"event": "ping"})
    assert res.status_code == 200
    assert res.json() == {"received": True, "payload": {"event": "ping"}}
    assert res.headers["x-webhook-timeout"] == "12"

    assert client.get("/webhooks/settings").json() == {"timeout": 12, "retries": 4}

    assert client.post("/webhooks/signed/receive", json={}).status_code == 401
    assert (
        client.post(
            "/webhooks/signed/receive",
            json={"ok": True},
            headers={"x-webhook-signature": "s3cr3t"},
        ).status_code
        == 200
    )

    asset_res = client.get("/webhooks/assets/dashboard.css")
    assert asset_res.status_code == 200
    assert asset_res.text == "body { color: black; }"

    fail_res = client.get("/webhooks/fail")
    assert fail_res.status_code == 502
    assert fail_res.json() == {
        "error": "delivery_failed",
        "message": "Delivery to https://example.test/hook failed with status 503",
    }
    assert reported == []

    assert app.run("webhooks:send", ["https://example.test/hook"]) == 0
    assert app.make("webhooks").sent == [("https://example.test/hook", {"event": "ping", "timeout": 12})]

    assert app.run("provider:publish", ["--provider=webhooks"]) == 0
    assert (app_dir / "config" / "webhooks.py").read_text(encoding="utf-8") == "WEBHOOK_CONFIG = True\n"
    assert (app_dir / "resources" / "css" / "logo.bin").read_bytes() == b"\x89PNG\r\n\x1a\n"


def test_install_command_publishes_stub_and_registers_provider(tmp_path: Path):
    stub_file = tmp_path / "config.py.stub"
    stub_file.write_text("class WebhookConfig:\n    pass\n", encoding="utf-8")

    app_dir = tmp_path / "app"
    bootstrap = app_dir / "bootstrap" / "application.py"
    bootstrap.parent.mkdir(parents=True)
    bootstrap.write_text(
        "from fastapi_startkit import Application\n\napp = Application(\n    providers=[\n    ],\n)\n",
        encoding="utf-8",
    )

    class WebhookInstallCommand(InstallCommand):
        name = "webhooks:install"
        description = "Publish config/webhooks.py and register WebhookProvider."

        stubs = ((stub_file, "config/webhooks.py"),)
        providers = (ProviderEntry.of("startkit_webhooks.WebhookProvider", "config.webhooks.WebhookConfig"),)

    class InstallProvider(Provider):
        @override
        def boot(self) -> None:
            self.commands([WebhookInstallCommand])

    app = Application(base_path=app_dir, providers=[InstallProvider])
    assert app.run("webhooks:install") == 0
    assert (app_dir / "config" / "webhooks.py").read_text(encoding="utf-8") == "class WebhookConfig:\n    pass\n"

    updated = bootstrap.read_text(encoding="utf-8")
    assert "from startkit_webhooks import WebhookProvider" in updated
    assert "from config.webhooks import WebhookConfig" in updated
    assert "(WebhookProvider, WebhookConfig)" in updated
