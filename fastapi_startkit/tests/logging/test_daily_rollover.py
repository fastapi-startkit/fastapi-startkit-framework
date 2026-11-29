import logging
import os
import tempfile
import threading
import unittest
from unittest.mock import patch

import pendulum

from fastapi_startkit.application import app as get_app
from fastapi_startkit.logging.channels import DailyChannel


class DailyRolloverTest(unittest.TestCase):
    day_one = pendulum.datetime(2026, 7, 20, 23, 59, 0, tz="UTC")
    day_two = pendulum.datetime(2026, 7, 21, 0, 1, 0, tz="UTC")

    def setUp(self):
        self.config = get_app().make("config")
        self.directory = tempfile.mkdtemp()
        self.root = logging.getLogger("root")
        self.existing_handlers = list(self.root.handlers)
        self.clock = self.day_one
        self.config.set("logging.channels.daily.days", 14)
        clock = patch("pendulum.now", side_effect=lambda *args, **kwargs: self.clock)
        clock.start()
        self.addCleanup(clock.stop)
        self.channel = DailyChannel(driver="daily", path=self.directory)

    def tearDown(self):
        for handler in list(self.root.handlers):
            if handler not in self.existing_handlers:
                self.root.removeHandler(handler)
                handler.close()
        self.config.set("logging.channels.daily.days", 14)

    def touch(self, name):
        open(os.path.join(self.directory, name), "w").close()

    def remaining(self):
        return sorted(os.listdir(self.directory))

    def read(self, name):
        with open(os.path.join(self.directory, name)) as file:
            return file.read()

    def test_a_write_after_midnight_goes_to_the_new_days_file(self):
        self.channel.info("before midnight")
        self.clock = self.day_two

        self.channel.info("after midnight")

        self.assertIn("before midnight", self.read("2026-07-20.log"))
        self.assertNotIn("after midnight", self.read("2026-07-20.log"))
        self.assertIn("after midnight", self.read("2026-07-21.log"))

    def test_the_previous_days_handle_is_closed_and_none_is_duplicated(self):
        self.channel.info("before midnight")
        previous = self.channel.driver.handler
        self.clock = self.day_two

        self.channel.info("after midnight")

        self.assertIsNone(previous.stream)
        ours = [handler for handler in self.root.handlers if handler not in self.existing_handlers]
        self.assertEqual(ours, [self.channel.driver.handler])

    def test_rolling_over_prunes_files_beyond_days(self):
        self.config.set("logging.channels.daily.days", 2)
        for name in ("2026-07-17.log", "2026-07-18.log", "2026-07-19.log"):
            self.touch(name)
        self.channel.info("before midnight")
        self.clock = self.day_two

        self.channel.info("after midnight")

        self.assertEqual(self.remaining(), ["2026-07-20.log", "2026-07-21.log"])

    def test_zero_days_keeps_every_file_after_rollover(self):
        self.config.set("logging.channels.daily.days", 0)
        self.touch("2020-01-01.log")
        self.clock = self.day_two

        self.channel.info("after midnight")

        self.assertEqual(self.remaining(), ["2020-01-01.log", "2026-07-20.log", "2026-07-21.log"])

    def test_writes_on_the_same_day_do_not_prune_again(self):
        with patch.object(DailyChannel, "prune") as prune:
            self.channel.info("one")
            self.channel.error("two")
            self.assertEqual(prune.call_count, 0)

            self.clock = self.day_two
            self.channel.info("three")
            self.channel.info("four")

        self.assertEqual(prune.call_count, 1)

    def test_concurrent_writes_after_midnight_roll_over_once(self):
        self.clock = self.day_two
        with patch.object(DailyChannel, "prune") as prune:
            threads = [threading.Thread(target=self.channel.info, args=("line",)) for _ in range(8)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

        self.assertEqual(prune.call_count, 1)
        self.assertTrue(self.channel.driver.path.endswith("2026-07-21.log"))
