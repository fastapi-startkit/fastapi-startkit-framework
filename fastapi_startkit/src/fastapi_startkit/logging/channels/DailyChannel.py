import os
import re
from pathlib import Path

import pendulum

from fastapi_startkit.facades import Config
from .BaseChannel import BaseChannel
from ..file import make_directory

DEFAULT_RETENTION_DAYS = 14
DATED_LOG = re.compile(r"^(\d{4}-\d{2}-\d{2})\.log$")


class DailyChannel(BaseChannel):
    def __init__(self, driver=None, path=None):
        path = path or Config.get("logging.channels.daily.path", "")
        path = os.path.join(path, self.get_time().to_date_string() + ".log")
        self.max_level = Config.get("logging.channels.daily.level")
        make_directory(path)
        self.driver = self.driver_class(driver or Config.get("logging.channels.daily.driver"))(
            path=path, max_level=self.max_level, on_rollover=self.prune_for_retention
        )
        self.prune(path, self.retention_days())

    def prune_for_retention(self, current_path: str) -> None:
        self.prune(current_path, self.retention_days())

    @staticmethod
    def retention_days() -> int:
        try:
            days = int(Config.get("logging.channels.daily.days"))
        except (TypeError, ValueError):
            return DEFAULT_RETENTION_DAYS
        return days if days >= 0 else DEFAULT_RETENTION_DAYS

    @staticmethod
    def is_dated_log(name: str) -> bool:
        match = DATED_LOG.match(name)
        if match is None:
            return False
        try:
            pendulum.from_format(match.group(1), "YYYY-MM-DD")
        except ValueError:
            return False
        return True

    def prune(self, current_path: str, days: int) -> None:
        if days == 0:
            return
        directory = os.path.dirname(current_path)
        current = os.path.basename(current_path)
        try:
            with os.scandir(directory) as entries:
                names = [entry.name for entry in entries if entry.is_file() and self.is_dated_log(entry.name)]
        except OSError:
            return
        kept = [current] + sorted((name for name in names if name != current), reverse=True)
        for stale in kept[days:]:
            try:
                Path(directory, stale).unlink(missing_ok=True)
            except OSError:
                continue

    def debug(self, message, *args, **kwargs):
        return self.driver.debug(message, *args, **kwargs)
