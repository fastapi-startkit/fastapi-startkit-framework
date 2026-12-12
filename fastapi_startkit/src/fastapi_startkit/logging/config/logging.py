from collections.abc import Mapping
from typing import Protocol, runtime_checkable
from dataclasses import field
from fastapi_startkit.configuration import Config
import dataclasses

from fastapi_startkit.environment import env
from fastapi_startkit.logging.config import StackChannel, DailyChannel, TerminalChannel


@dataclasses.dataclass
class LoggingConfig(Config):
    default: str = env("LOG_CHANNEL", "stack")
    level: str = env("LOG_LEVEL", "info")

    channels: dict[str, Config] = field(
        default_factory=lambda: {
            "stack": StackChannel(driver="stack", channels=["daily", "terminal"]),
            "daily": DailyChannel(
                level=env("LOG_DAILY_LEVEL", "debug"),
                path=env("LOG_DAILY_PATH", "storage/logs"),
                days=env("LOG_DAILY_DAYS", 14),
            ),
            "terminal": TerminalChannel(
                level=env("LOG_TERMINAL_LEVEL", "info"),
            ),
        }
    )


@runtime_checkable
class LoggingSettings(Protocol):
    @property
    def default(self) -> str: ...

    @property
    def level(self) -> str: ...

    @property
    def channels(self) -> Mapping[str, Config]: ...
