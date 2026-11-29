import glob
import os

from fastapi_startkit.facades import Config
from .BaseChannel import BaseChannel
from ..file import make_directory


class DailyChannel(BaseChannel):
    def __init__(self, driver=None, path=None):
        path = path or Config.get("logging.channels.daily.path", "")
        path = os.path.join(path, self.get_time().to_date_string() + ".log")
        self.max_level = Config.get("logging.channels.daily.level")
        make_directory(path)
        self.driver = self.driver_class(driver or Config.get("logging.channels.daily.driver"))(
            path=path, max_level=self.max_level
        )
        days = Config.get("logging.channels.daily.days")
        self.prune(os.path.dirname(path), 14 if days is None else int(days))

    def prune(self, directory: str, days: int) -> None:
        if days <= 0:
            return
        dated_logs = sorted(glob.glob(os.path.join(directory, "????-??-??.log")), reverse=True)
        for stale in dated_logs[days:]:
            os.remove(stale)

    def debug(self, message, *args, **kwargs):
        return self.driver.debug(message, *args, **kwargs)
