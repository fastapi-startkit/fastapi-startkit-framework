from dataclasses import field
from fastapi_startkit.configuration import Config
import dataclasses

from fastapi_startkit.environment import env
from fastapi_startkit.logging.config import DailyChannel, TerminalChannel, StackChannel


@dataclasses.dataclass
class LoggingConfig(Config):
    default: str = env("LOG_CHANNEL", "terminal")

    channels: dict[str, Config] = field(
        default_factory=lambda: {
            "stack": StackChannel(driver="stack", channels=["daily", "terminal"]),
            "daily": DailyChannel(
                level=env("LOG_DAILY_LEVEL", "info"),
                path=env("LOG_DAILY_PATH", "storage/logs"),
                days=env("LOG_DAILY_DAYS", 14),
            ),
            "terminal": TerminalChannel(
                level=env("LOG_TERMINAL_LEVEL", "info"),
            ),
        }
    )
