from dataclasses import dataclass, field
import os
from types import SimpleNamespace
from typing import Protocol, runtime_checkable

from fastapi_startkit.configuration import Config
from fastapi_startkit.environment import env as environment_value, value


@runtime_checkable
class AppConfigProtocol(Protocol):
    name: str
    env: str
    debug: bool
    timezone: str


@dataclass
class AppConfig(Config):
    name: str = field(default_factory=lambda: os.getenv("APP_NAME", "FastAPI starter kit"))
    env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    debug: bool = environment_value("APP_DEBUG", True)
    timezone: str = field(default_factory=lambda: os.getenv("APP_TIMEZONE", "UTC"))


def default_app_config() -> SimpleNamespace:
    return SimpleNamespace(
        name=os.getenv("APP_NAME", "FastAPI starter kit"),
        env=os.getenv("APP_ENV", "development"),
        debug=value(environment_value("APP_DEBUG", True)),
        timezone=os.getenv("APP_TIMEZONE", "UTC"),
    )
