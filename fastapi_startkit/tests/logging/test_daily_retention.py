import logging
import os
import tempfile
import unittest
from unittest.mock import patch

import pendulum

from fastapi_startkit.application import app as get_app
from fastapi_startkit.facades import Config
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

    def test_keeps_only_newest_days_files(self):
        for day in range(1, 20):
            self.touch(f"2026-07-{day:02d}.log")

        self.open_channel()

        expected = [f"2026-07-{day:02d}.log" for day in range(7, 21)]
        self.assertEqual(self.remaining(), expected)

    def test_honours_configured_days(self):
        self.config.set("logging.channels.daily.days", 2)
        for name in ("2026-07-17.log", "2026-07-18.log", "2026-07-19.log"):
            self.touch(name)

        self.open_channel()

        self.assertEqual(self.remaining(), ["2026-07-19.log", "2026-07-20.log"])

    def test_zero_days_keeps_everything(self):
        self.config.set("logging.channels.daily.days", 0)
        for name in ("2020-01-01.log", "2020-01-02.log"):
            self.touch(name)

        self.open_channel()

        self.assertEqual(self.remaining(), ["2020-01-01.log", "2020-01-02.log", "2026-07-20.log"])

    def test_future_dated_file_does_not_evict_todays_file(self):
        self.config.set("logging.channels.daily.days", 1)
        self.touch("2026-07-25.log")
        self.touch("2026-07-26.log")

        self.open_channel()

        self.assertIn("2026-07-20.log", self.remaining())

    def test_invalid_days_fall_back_to_fourteen(self):
        for value in ("abc", "", None, -3):
            with self.subTest(value=value):
                self.config.set("logging.channels.daily.days", value)
                self.assertEqual(DailyChannel.retention_days(), 14)

    def test_numeric_string_days_is_honoured(self):
        self.config.set("logging.channels.daily.days", "3")
        self.assertEqual(DailyChannel.retention_days(), 3)

    def test_negative_days_prunes_like_default(self):
        self.config.set("logging.channels.daily.days", -1)
        for day in range(1, 20):
            self.touch(f"2026-07-{day:02d}.log")

        self.open_channel()

        self.assertEqual(len(self.remaining()), 14)

    def test_unlink_failure_does_not_crash(self):
        self.config.set("logging.channels.daily.days", 1)
        self.touch("2026-07-01.log")

        with patch("pathlib.Path.unlink", side_effect=PermissionError):
            self.open_channel()

        self.assertIn("2026-07-01.log", self.remaining())

    def test_unreadable_directory_does_not_crash(self):
        self.touch("2026-07-01.log")

        with patch("os.scandir", side_effect=PermissionError):
            channel = self.open_channel()

        self.assertTrue(channel.driver.path.endswith("2026-07-20.log"))

    def test_rejects_impossible_dates(self):
        self.config.set("logging.channels.daily.days", 1)
        self.touch("2026-13-45.log")
        self.touch("2026-07-01.log")

        self.open_channel()

        self.assertEqual(self.remaining(), ["2026-07-20.log", "2026-13-45.log"])

    def test_missing_days_falls_back_to_fourteen(self):
        original = Config.get

        def without_days(key, default=None):
            return default if key.endswith("daily.days") else original(key, default)

        for day in range(1, 20):
            self.touch(f"2026-07-{day:02d}.log")

        with patch.object(Config, "get", side_effect=without_days):
            self.open_channel()

        self.assertEqual(len(self.remaining()), 14)

    def test_ignores_files_that_are_not_dated_logs(self):
        self.config.set("logging.channels.daily.days", 1)
        for name in ("notes.txt", "laravel.log", "2020-01-01.txt", "2020-01-01.log"):
            self.touch(name)

        self.open_channel()

        self.assertEqual(self.remaining(), ["2020-01-01.txt", "2026-07-20.log", "laravel.log", "notes.txt"])
