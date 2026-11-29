import os

import pendulum

from fastapi_startkit.facades import Config
from .BaseChannel import BaseChannel
from ..file import make_directory


class DailyChannel(BaseChannel):
    def __init__(self, driver=None, path=None):
        path = path or Config.get("logging.channels.daily.path", "")
        path = os.path.join(path, self.get_time().to_date_string() + ".log")
        self.max_level = Config.get("logging.channels.daily.level")
        make_directory(path)
        self.prune(os.path.dirname(path), int(Config.get("logging.channels.daily.days", 14)))
        self.driver = self.driver_class(driver or Config.get("logging.channels.daily.driver"))(
            path=path, max_level=self.max_level
        )

    def prune(self, directory, days):
        cutoff = self.get_time().date().subtract(days=days)
        for name in os.listdir(directory):
            stem, extension = os.path.splitext(name)
            if extension != ".log":
                continue
            try:
                logged_on = pendulum.parse(stem, exact=True)
            except ValueError:
                continue
            if isinstance(logged_on, pendulum.Date) and logged_on <= cutoff:
                os.remove(os.path.join(directory, name))

    def debug(self, message, *args, **kwargs):
        return self.driver.debug(message, *args, **kwargs)
