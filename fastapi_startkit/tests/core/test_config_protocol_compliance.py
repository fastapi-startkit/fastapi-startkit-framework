from dataclasses import dataclass
from pathlib import Path
import tempfile
from typing import Protocol, get_type_hints, runtime_checkable
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

import fastapi_startkit
from fastapi_startkit import AppConfigProtocol, Config, Depends
import fastapi_startkit.config as app_config_module
import fastapi_startkit.config.app as app_config_file
import fastapi_startkit.config.protocol as app_config_protocol_module
from fastapi_startkit.application import Application
from fastapi_startkit.cache.config import CacheConfig, CacheSettings
from fastapi_startkit.cache.provider import CacheProvider
from fastapi_startkit.config import AppConfig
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
        self.assertIs(fastapi_startkit.AppConfigProtocol, AppConfigProtocol)
        self.assertIn("AppConfigProtocol", fastapi_startkit.__all__)
        self.assertIs(app_config_module.AppConfigProtocol, AppConfigProtocol)
        self.assertIn("AppConfigProtocol", app_config_module.__all__)
        self.assertIs(app_config_protocol_module.AppConfigProtocol, AppConfigProtocol)
        self.assertEqual(AppConfigProtocol.__module__, "fastapi_startkit.config.protocol")
        self.assertFalse(hasattr(app_config_file, "AppConfigProtocol"))
        self.assertFalse(hasattr(app_config_file, "default_app_config"))

    def test_provider_init_annotated_with_app_config_protocol(self):
        hints = get_type_hints(
            Provider.__init__,
            localns={"Application": Application, "AppConfigProtocol": AppConfigProtocol},
        )
        self.assertEqual(hints["application"], Application[AppConfigProtocol])

    def test_application_binds_app_config_protocol_for_default_and_plain_dataclass(self):
        default_app = Application(base_path=self.tmp_path)
        self.assertIsInstance(default_app.config, AppConfig)
        self.assertIsInstance(default_app.config, AppConfigProtocol)
        self.assertIs(Config.resolve(AppConfigProtocol), default_app.config)
        self.assertIs(Config.resolve(AppConfig), default_app.config)

        app = Application(base_path=self.tmp_path, config=PlainAppConfig)
        self.assertIs(Config.resolve(AppConfigProtocol), app.config)
        self.assertIs(Config.resolve(PlainAppConfig), app.config)
        self.assertEqual(Depends(AppConfigProtocol).name, "Plain App")
        self.assertEqual(Depends(PlainAppConfig).tenant_id, "acme")

        api = FastAPI()

        @api.get("/app")
        def show(settings: AppConfigProtocol = Depends(AppConfigProtocol)):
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

        with self.assertRaisesRegex(TypeError, "Application requires AppConfigProtocol; missing attributes:"):
            Application(base_path=self.tmp_path, config=IncompleteAppConfig)

    def test_resolve_config_binds_protocol_for_default_full_and_partial_sources(self):
        Application(base_path=self.tmp_path, providers=[SampleProvider])
        default_bound = Config.resolve(SampleConfigProtocol)
        self.assertIsInstance(default_bound, SampleConfig)
        self.assertIsInstance(default_bound, SampleConfigProtocol)
        self.assertIs(Config.resolve(SampleConfig), default_bound)
        self.assertEqual((default_bound.host, default_bound.port), ("127.0.0.1", 8000))
        self.assertEqual(Depends(SampleConfigProtocol).port, 8000)

        full = FullSampleConfig()
        api = FastAPI()
        Application(base_path=self.tmp_path, fastapi=api, providers=[(SampleProvider, full)])
        self.assertIs(Config.resolve(SampleConfigProtocol), full)
        self.assertIs(Config.resolve(FullSampleConfig), full)
        self.assertEqual(Config.get("sample.extra_flag"), "enabled")

        @api.get("/sample")
        def show_sample(settings: SampleConfigProtocol = Depends(SampleConfigProtocol)):
            return {"same": settings is full, "port": settings.port}

        self.assertEqual(TestClient(api).get("/sample").json(), {"same": True, "port": 9000})

        for partial in (PartialSampleConfig(), {"port": 9001}):
            with self.subTest(source=type(partial).__name__):
                Application(base_path=self.tmp_path, providers=[(SampleProvider, partial)])
                resolved = Config.resolve(SampleConfigProtocol)
                self.assertIsInstance(resolved, SampleConfig)
                self.assertIsInstance(resolved, SampleConfigProtocol)
                self.assertIs(Config.resolve(SampleConfig), resolved)
                self.assertEqual((resolved.host, resolved.port), ("127.0.0.1", 9001))
                self.assertEqual(Depends(SampleConfigProtocol).port, 9001)

    def test_resolve_config_merges_partial_override_onto_framework_config_subclass(self):
        Application(base_path=self.tmp_path, providers=[(CacheProvider, PartialCacheConfig())])
        resolved = Config.resolve(CacheSettings)
        self.assertIsInstance(resolved, CacheConfig)
        self.assertIs(Config.resolve(CacheConfig), resolved)
        self.assertEqual(resolved.default, "array")
        self.assertEqual(resolved.prefix, CacheConfig().prefix)
