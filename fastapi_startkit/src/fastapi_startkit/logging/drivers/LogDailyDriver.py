import os
import threading
from typing import Callable

from .LogSingleDriver import LogSingleDriver


class LogDailyDriver(LogSingleDriver):
    def __init__(
        self, *args, path: str, max_level: str | None = None, on_rollover: Callable[[str], None] | None = None, **kwargs
    ):
        super().__init__(*args, path=path, max_level=max_level, **kwargs)
        self.directory = os.path.dirname(path)
        self.date = os.path.basename(path).removesuffix(".log")
        self.on_rollover = on_rollover
        self.rollover_lock = threading.Lock()

    def change_format(self, changed_format):
        self.roll_to_today()
        super().change_format(changed_format)

    def roll_to_today(self):
        today = self.get_time().to_date_string()
        if today == self.date:
            return

        with self.rollover_lock:
            if today == self.date:
                return

            self.path = os.path.join(self.directory, today + ".log")
            if self.on_rollover is not None:
                self.on_rollover(self.path)
            self.date = today
