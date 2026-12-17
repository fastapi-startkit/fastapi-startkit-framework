from dataclasses import dataclass
from pathlib import Path
import tempfile
from typing import Protocol, get_type_hints, runtime_checkable
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

import fastapi_startkit
from fastapi_startkit import AppConfig, Config, Depends
import fastapi_startkit.config as app_config_module
import fastapi_startkit.config.app as app_config_file
import fastapi_startkit.config.default as app_config_default_module
from fastapi_startkit.application import Application
from fastapi_startkit.config import DefaultAppConfig
from fastapi_startkit.container.container import Container
from fastapi_startkit.support import Provider


@dataclass
class PlainAppConfig:
    name: str = "Plain App"
    environment: str = "testing"
    debug: bool = False
    timezone: str = "UTC"
    tenant_id: str = "acme"


@runtime_checkable
class SampleConfigProtocol(Protocol):
    @property
    def host(self) -> str: ...

    @property
    def port(self) -> int: ...


@dataclass
class SampleConfig:
    host: str = "127.0.0.1"
    port: int = 8000


class SampleProvider(Provider):
    provider_key = "sample"

    def register(self) -> None:
        self.merge_config_from(self.resolve_config(SampleConfig, SampleConfigProtocol), self.provider_key)


@dataclass
class FullSampleConfig:
    host: str = "0.0.0.0"
    port: int = 9000
    extra_flag: str = "enabled"


@dataclass
class PartialSampleConfig:
    port: int = 9001


@dataclass
class PartialCacheConfig:
    default: str = "array"


class TestCoreConfigProtocolCompliance(unittest.TestCase):
    def setUp(self):
        self.tmp_path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.previous_container = Container._instance
        self.addCleanup(Container.set_instance, self.previous_container)

    def test_app_config_protocol_exported_at_root_and_config_package(self):
        self.assertIs(fastapi_startkit.AppConfig, AppConfig)
        self.assertIn("AppConfig", fastapi_startkit.__all__)
        self.assertIs(app_config_module.AppConfig, AppConfig)
        self.assertIn("AppConfig", app_config_module.__all__)
        self.assertIs(app_config_file.AppConfig, AppConfig)
        self.assertEqual(AppConfig.__module__, "fastapi_startkit.config.app")
        self.assertIs(app_config_default_module.AppConfig, DefaultAppConfig)
        self.assertFalse(hasattr(app_config_file, "default_app_config"))

    def test_provider_init_annotated_with_app_config_protocol(self):
        hints = get_type_hints(
            Provider.__init__,
            localns={"Application": Application, "AppConfig": AppConfig},
        )
        self.assertEqual(hints["application"], Application[AppConfig])

    def test_application_binds_app_config_protocol_for_default_and_plain_dataclass(self):
        default_app = Application(base_path=self.tmp_path)
        self.assertIsInstance(default_app.config, DefaultAppConfig)
        self.assertIsInstance(default_app.config, AppConfig)
        self.assertIs(Config.resolve(AppConfig), default_app.config)
        self.assertIs(Config.resolve(DefaultAppConfig), default_app.config)

        app = Application(base_path=self.tmp_path, config=PlainAppConfig)
        self.assertIs(Config.resolve(AppConfig), app.config)
        self.assertIs(Config.resolve(PlainAppConfig), app.config)
        self.assertEqual(Depends(AppConfig).name, "Plain App")
        self.assertEqual(Depends(PlainAppConfig).tenant_id, "acme")

        api = FastAPI()

        @api.get("/app")
        def show(settings: AppConfig = Depends(AppConfig)):
            return {"name": settings.name, "environment": settings.environment}

        self.assertEqual(TestClient(api).get("/app").json(), {"name": "Plain App", "environment": "testing"})

    def test_app_provider_publishes_config_app_and_not_protocol(self):
        app = Application(base_path=self.tmp_path)
        published = app.published_resources.get("app", {})
        self.assertIn("config/app.py", published.values())
        self.assertNotIn("config/protocol.py", published.values())

    def test_application_rejects_incomplete_app_config(self):
        @dataclass
        class IncompleteAppConfig:
            name: str = "broken"

        with self.assertRaisesRegex(TypeError, "Application requires AppConfig; missing attributes:"):
            Application(base_path=self.tmp_path, config=IncompleteAppConfig)
