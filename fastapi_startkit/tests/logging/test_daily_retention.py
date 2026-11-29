import logging
import os
import tempfile
import unittest
from unittest.mock import patch

import pendulum

from fastapi_startkit.application import app as get_app
from fastapi_startkit.logging.channels import DailyChannel
from fastapi_startkit.logging.config import LoggingConfig
from fastapi_startkit.logging.config import channels as config_channels


class DailyRetentionTest(unittest.TestCase):
    today = pendulum.datetime(2026, 7, 20, 12, 0, 0, tz="UTC")

    def setUp(self):
        self.config = get_app().make("config")
        self.directory = tempfile.mkdtemp()
        self.root = logging.getLogger("root")
        self.existing_handlers = list(self.root.handlers)

    def tearDown(self):
        for handler in list(self.root.handlers):
            if handler not in self.existing_handlers:
                self.root.removeHandler(handler)
                handler.close()
        self.config.set("logging.channels.daily.days", 14)

    def touch(self, name):
        open(os.path.join(self.directory, name), "w").close()

    def open_channel(self):
        with patch("pendulum.now", return_value=self.today):
            return DailyChannel(driver="daily", path=self.directory)

    def remaining(self):
        return sorted(os.listdir(self.directory))

    def test_default_days_is_fourteen(self):
        self.assertEqual(config_channels.DailyChannel().days, 14)
        self.assertEqual(LoggingConfig().channels["daily"].days, 14)

    def test_removes_files_older_than_days(self):
        self.config.set("logging.channels.daily.days", 14)
        for name in ("2026-07-05.log", "2026-07-06.log", "2026-07-07.log", "2026-07-19.log"):
            self.touch(name)

        self.open_channel()

        self.assertEqual(self.remaining(), ["2026-07-07.log", "2026-07-19.log", "2026-07-20.log"])

    def test_honours_configured_days(self):
        self.config.set("logging.channels.daily.days", 2)
        for name in ("2026-07-17.log", "2026-07-18.log", "2026-07-19.log"):
            self.touch(name)

        self.open_channel()

        self.assertEqual(self.remaining(), ["2026-07-19.log", "2026-07-20.log"])

    def test_missing_days_falls_back_to_fourteen(self):
        self.config.set("logging.channels.daily.days", None)
        self.touch("2026-07-01.log")
        self.touch("2026-07-10.log")

        with patch("fastapi_startkit.logging.channels.DailyChannel.Config.get", side_effect=lambda key, default=None: default if key.endswith("days") else self.config.get(key, default)):
            self.open_channel()

        self.assertEqual(self.remaining(), ["2026-07-10.log", "2026-07-20.log"])

    def test_ignores_files_that_are_not_dated_logs(self):
        for name in ("notes.txt", "laravel.log", "2020-01-01.txt", "2020-01-01.log"):
            self.touch(name)

        self.open_channel()

        self.assertEqual(self.remaining(), ["2020-01-01.txt", "2026-07-20.log", "laravel.log", "notes.txt"])
