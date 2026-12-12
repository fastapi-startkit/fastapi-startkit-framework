from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from fastapi_startkit.application import Application
from fastapi_startkit.configuration.config import Config
from fastapi_startkit.environment import env
from fastapi_startkit.fastapi import Depends
from fastapi_startkit.masoniteorm import DatabaseConfig, DBConfig, SQLiteConfig
from fastapi_startkit.masoniteorm.providers.DatabaseProvider import DatabaseProvider


@dataclass
class PlainDatabaseConfig:
    default: str = "sqlite"
    connections: dict[str, DBConfig] = field(
        default_factory=lambda: {"sqlite": SQLiteConfig(url="sqlite+aiosqlite:///:memory:")}
    )
    migrations: dict[str, str] = field(default_factory=lambda: {"table": "m", "directory": "d"})


def test_env_value_resolves_with_default_type(monkeypatch):
    monkeypatch.setenv("POOL_SIZE", "12")
    monkeypatch.delenv("MISSING_FLAG", raising=False)

    assert cast(object, env("POOL_SIZE", 5)).value() == 12  # type: ignore[attr-defined]
    assert cast(object, env("MISSING_FLAG", True)).value() == True  # type: ignore[attr-defined]  # noqa: E712


def test_env_still_works_as_dataclass_field(monkeypatch):
    monkeypatch.setenv("POOL_SIZE", "7")

    @dataclass
    class Settings:
        pool: int = env("POOL_SIZE", 5)

    assert Settings().pool == 7


def test_depends_returns_registered_config_instance(tmp_path: Path):
    source = PlainDatabaseConfig(default="sqlite")
    Application(base_path=str(tmp_path), providers=[(DatabaseProvider, source)])
    api = FastAPI()

    @api.get("/default")
    def default(config: PlainDatabaseConfig = Depends(PlainDatabaseConfig)):
        assert config is source
        return {"default": config.default}

    @api.get("/framework")
    def framework(config: DatabaseConfig = Depends(DatabaseConfig)):
        assert config is source
        return {"ok": True}

    client = TestClient(api)
    assert client.get("/default").json() == {"default": "sqlite"}
    assert client.get("/framework").json() == {"ok": True}


def test_config_resolve_works_without_http(tmp_path: Path):
    source = PlainDatabaseConfig()
    Application(base_path=str(tmp_path), providers=[(DatabaseProvider, source)])

    assert Config.resolve(PlainDatabaseConfig) is source
