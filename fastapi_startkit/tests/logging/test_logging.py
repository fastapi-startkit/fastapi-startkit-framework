import io
import logging
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import MagicMock, patch

import requests

from fastapi_startkit.application import Application, app as get_app
from fastapi_startkit.logging.ChannelFactory import ChannelFactory
from fastapi_startkit.logging.channels import (
    DailyChannel,
    SingleChannel,
    SlackChannel,
    StackChannel,
    SyslogChannel,
    TerminalChannel,
)
from fastapi_startkit.logging.channels.BaseChannel import BaseChannel
from fastapi_startkit.logging.channels.MultiBaseChannel import MultiBaseChannel
from fastapi_startkit.logging.config import LoggingConfig
from fastapi_startkit.logging.config import channels as config_channels
from fastapi_startkit.logging.drivers.BaseDriver import BaseDriver
from fastapi_startkit.logging.drivers.LogDailyDriver import LogDailyDriver
from fastapi_startkit.logging.drivers.LogSingleDriver import LogSingleDriver
from fastapi_startkit.logging.drivers.LogSlackDriver import LogSlackDriver, SlackApiError, SlackChannelNotFound
from fastapi_startkit.logging.drivers.LogSyslogDriver import LogSyslogDriver
from fastapi_startkit.logging.drivers.LogTerminalDriver import LogTerminalDriver
from fastapi_startkit.logging.factory import DriverFactory
from fastapi_startkit.logging.file import make_directory
from fastapi_startkit.logging.handler import LoggingHandler
from fastapi_startkit.logging.listeners import LoggerExceptionListener
from fastapi_startkit.logging.logger import Log
from fastapi_startkit.logging.managers import LoggingManager
from fastapi_startkit.logging.providers.log_provider import LogProvider


_saved_state = {}


def setUpModule():
    """Boot a testing Application with the LogProvider so the logging config,
    the channel/driver factories, and the `logger` channel are wired up exactly
    as they are at runtime — the framework does the registration, not the test.

    Booting installs a global LoggingHandler on the real root logger and swaps
    the global app singleton, so both are captured here and restored in
    tearDownModule to stop this module's setup from leaking into other tests.
    """
    from fastapi_startkit.container.container import Container

    root = logging.getLogger()
    _saved_state["handlers"] = list(root.handlers)
    _saved_state["level"] = root.level
    try:
        _saved_state["app"] = Container.instance()
    except Exception:
        _saved_state["app"] = None

    Application(providers=[LogProvider])


def tearDownModule():
    """Restore the real root logger and the global app singleton."""
    from fastapi_startkit.container.container import Container

    root = logging.getLogger()
    for handler in list(root.handlers):
        if handler not in _saved_state.get("handlers", []):
            root.removeHandler(handler)
    root.setLevel(_saved_state.get("level", logging.WARNING))

    Log.instance = None
    if _saved_state.get("app") is not None:
        Container.set_instance(_saved_state["app"])


class RecordingDriver(BaseDriver):
    """A driver that records the level methods invoked on it."""

    def __init__(self, should_run=True):
        self._should_run = should_run
        self.calls = []

    def should_run(self, level, max_level):
        return self._should_run

    def _record(self, level):
        def method(message, *args, **kwargs):
            self.calls.append((level, message))
            return f"{level}:{message}"

        return method

    def __getattr__(self, name):
        if name in BaseDriver.levels:
            return self._record(name)
        raise AttributeError(name)


class ChannelFactoryTest(unittest.TestCase):
    def test_make_returns_registered_channel_classes(self):
        self.assertIs(ChannelFactory.make("single"), SingleChannel)
        self.assertIs(ChannelFactory.make("daily"), DailyChannel)
        self.assertIs(ChannelFactory.make("terminal"), TerminalChannel)
        self.assertIs(ChannelFactory.make("stack"), StackChannel)

    def test_make_returns_none_for_unknown_channel(self):
        self.assertIsNone(ChannelFactory.make("does-not-exist"))

    def test_register_adds_new_channels(self):
        marker = object()
        try:
            ChannelFactory.register({"custom_test_channel": marker})
            self.assertIs(ChannelFactory.make("custom_test_channel"), marker)
        finally:
            ChannelFactory.channels.pop("custom_test_channel", None)


class DriverFactoryTest(unittest.TestCase):
    def test_make_maps_names_to_driver_classes(self):
        self.assertIs(DriverFactory.make("single"), LogSingleDriver)
        self.assertIs(DriverFactory.make("daily"), LogDailyDriver)
        self.assertIs(DriverFactory.make("slack"), LogSlackDriver)
        self.assertIs(DriverFactory.make("syslog"), LogSyslogDriver)
        self.assertIs(DriverFactory.make("terminal"), LogTerminalDriver)

    def test_make_returns_none_for_unknown_driver(self):
        self.assertIsNone(DriverFactory.make("unknown"))


class BaseDriverShouldRunTest(unittest.TestCase):
    def setUp(self):
        self.driver = BaseDriver()

    def test_returns_true_when_no_max_level(self):
        self.assertTrue(self.driver.should_run("debug", None))

    def test_more_severe_level_runs_under_a_less_severe_threshold(self):
        # error (index 3) is more severe than info (index 6)
        self.assertTrue(self.driver.should_run("error", "info"))

    def test_less_severe_level_is_filtered_out(self):
        # debug (index 7) is less severe than info (index 6)
        self.assertFalse(self.driver.should_run("debug", "info"))

    def test_equal_level_runs(self):
        self.assertTrue(self.driver.should_run("info", "info"))

    def test_get_time_returns_formatted_datetime(self):
        self.assertIsInstance(self.driver.get_time().to_datetime_string(), str)


class BaseChannelTest(unittest.TestCase):
    def _channel(self, should_run=True, max_level="debug"):
        channel = BaseChannel()
        channel.driver = RecordingDriver(should_run=should_run)
        channel.max_level = max_level
        return channel

    def test_level_methods_delegate_to_driver_when_allowed(self):
        channel = self._channel(should_run=True)
        for level in ("emergency", "alert", "critical", "error", "warning", "notice", "info", "debug"):
            result = getattr(channel, level)("message")
            self.assertEqual(result, f"{level}:message")
        self.assertEqual(len(channel.driver.calls), 8)

    def test_level_methods_are_suppressed_when_not_allowed(self):
        channel = self._channel(should_run=False)
        self.assertIsNone(channel.info("message"))
        self.assertIsNone(channel.error("message"))
        self.assertEqual(channel.driver.calls, [])

    def test_log_reports_whether_level_should_run(self):
        self.assertTrue(self._channel(should_run=True).log("info", "m"))
        self.assertFalse(self._channel(should_run=False).log("info", "m"))

    def test_channel_builds_a_new_channel_instance(self):
        channel = self._channel()
        self.assertIsInstance(channel.channel("terminal"), TerminalChannel)

    def test_channel_raises_for_unknown_channel(self):
        with self.assertRaisesRegex(ValueError, "Unknown log channel"):
            self._channel().channel("does-not-exist")

    def test_driver_class_raises_for_unknown_driver(self):
        with self.assertRaisesRegex(ValueError, "Unknown log driver"):
            BaseChannel.driver_class("does-not-exist")


class MultiBaseChannelTest(unittest.TestCase):
    def _multi(self, should_run=True):
        inner = BaseChannel()
        inner.driver = RecordingDriver(should_run=should_run)
        inner.max_level = "debug"
        multi = MultiBaseChannel()
        multi.channels = [inner]
        return multi, inner

    def test_broadcasts_each_level_to_all_channels(self):
        multi, inner = self._multi(should_run=True)
        for level in ("emergency", "alert", "critical", "error", "warning", "notice", "info", "debug"):
            getattr(multi, level)("message")
        recorded = [level for level, _ in inner.driver.calls]
        self.assertEqual(
            recorded,
            ["emergency", "alert", "critical", "error", "warning", "notice", "info", "debug"],
        )

    def test_skips_channels_that_should_not_run(self):
        multi, inner = self._multi(should_run=False)
        multi.info("message")
        multi.error("message")
        self.assertEqual(inner.driver.calls, [])


class TerminalDriverTest(unittest.TestCase):
    def setUp(self):
        self.driver = LogTerminalDriver()

    def test_get_format_includes_time_level_and_message(self):
        formatted = self.driver.get_format("hello", "INFO")
        self.assertIn("INFO", formatted)
        self.assertIn("hello", formatted)
        self.assertRegex(formatted, r"\d{4}-\d{2}-\d{2}")

    def test_each_level_writes_to_stdout(self):
        for level, method in (
            ("EMERGENCY", self.driver.emergency),
            ("ALERT", self.driver.alert),
            ("CRITICAL", self.driver.critical),
            ("ERROR", self.driver.error),
            ("WARNING", self.driver.warning),
            ("NOTICE", self.driver.notice),
            ("INFO", self.driver.info),
            ("DEBUG", self.driver.debug),
        ):
            buffer = io.StringIO()
            with redirect_stdout(buffer):
                method("payload")
            output = buffer.getvalue()
            self.assertIn(level, output)
            self.assertIn("payload", output)


class SingleDriverTest(unittest.TestCase):
    def setUp(self):
        # The single/syslog drivers log through the "root"-named logger; disable
        # propagation so records do not reach the installed LoggingHandler.
        self.root_named = logging.getLogger("root")
        self._propagate = self.root_named.propagate
        self.root_named.propagate = False
        self._existing_handlers = list(self.root_named.handlers)

    def tearDown(self):
        for handler in list(self.root_named.handlers):
            if handler not in self._existing_handlers:
                self.root_named.removeHandler(handler)
                handler.close()
        self.root_named.propagate = self._propagate

    def test_writes_formatted_levels_to_the_file(self):
        import tempfile
        import os

        fd, path = tempfile.mkstemp(suffix=".log")
        os.close(fd)
        try:
            driver = LogSingleDriver(path=path, max_level="debug")
            driver.error("boom")
            driver.info("ping")
            with open(path) as handle:
                contents = handle.read()
            self.assertIn("ERROR", contents)
            self.assertIn("boom", contents)
            self.assertIn("INFO", contents)
            self.assertIn("ping", contents)
        finally:
            os.remove(path)

    def test_change_format_replaces_handlers(self):
        import tempfile
        import os

        fd, path = tempfile.mkstemp(suffix=".log")
        os.close(fd)
        try:
            driver = LogSingleDriver(path=path, max_level="debug")
            before = len(driver.log.handlers)
            driver.change_format("%(message)s")
            self.assertLessEqual(len(driver.log.handlers), before)
            self.assertTrue(len(driver.log.handlers) >= 1)
        finally:
            os.remove(path)


class SlackDriverTest(unittest.TestCase):
    def _driver(self, **overrides):
        options = {"token": "xoxb-tok", "channel": "#alerts", "username": "bot", "emoji": ":x:"}
        return LogSlackDriver(**{**options, **overrides})

    def _post(self, body):
        response = MagicMock(status_code=200)
        response.json.return_value = body
        return patch("fastapi_startkit.logging.drivers.LogSlackDriver.requests.post", return_value=response)

    def test_get_format_includes_level_and_message(self):
        formatted = self._driver().get_format("hi", "ERROR")
        self.assertIn("ERROR", formatted)
        self.assertIn("hi", formatted)

    def test_error_posts_to_chat_post_message_with_channel_name(self):
        with self._post({"ok": True}) as post:
            self._driver().error("boom")

        post.assert_called_once()
        self.assertEqual(post.call_args.args, ("https://slack.com/api/chat.postMessage",))
        kwargs = post.call_args.kwargs
        self.assertEqual(kwargs["headers"], {"Authorization": "Bearer xoxb-tok"})
        self.assertEqual(kwargs["json"]["channel"], "#alerts")
        self.assertIn("ERROR - boom", kwargs["json"]["text"])
        self.assertEqual(kwargs["json"]["username"], "bot")
        self.assertEqual(kwargs["json"]["icon_emoji"], ":x:")
        self.assertNotIn("token", kwargs["json"])

    def test_unset_username_is_not_sent(self):
        with self._post({"ok": True}) as post:
            self._driver(username=None).info("ping")

        self.assertNotIn("username", post.call_args.kwargs["json"])

    def test_post_raises_slack_api_error_on_error_response(self):
        with self._post({"ok": False, "error": "not_authed"}):
            with self.assertRaisesRegex(SlackApiError, "not_authed"):
                self._driver().post("boom")

    def test_post_raises_slack_channel_not_found(self):
        with self._post({"ok": False, "error": "channel_not_found"}):
            with self.assertRaisesRegex(SlackChannelNotFound, "#alerts"):
                self._driver().post("boom")

    def test_post_reports_unknown_error_without_error_key(self):
        with self._post({"ok": False}):
            with self.assertRaisesRegex(SlackApiError, "unknown_error"):
                self._driver().post("boom")

    def test_error_response_is_written_to_stderr(self):
        stderr = io.StringIO()
        with self._post({"ok": False, "error": "not_authed"}), redirect_stderr(stderr):
            self._driver().error("boom")

        self.assertIn("not_authed", stderr.getvalue())

    def test_request_exceptions_are_written_to_stderr(self):
        for failure in (requests.ConnectionError("refused"), requests.Timeout("slow")):
            stderr = io.StringIO()
            with self._post({"ok": True}) as post, redirect_stderr(stderr):
                post.side_effect = failure
                self._driver().error("boom")

            self.assertIn(str(failure), stderr.getvalue())

    def test_http_error_status_is_written_to_stderr(self):
        stderr = io.StringIO()
        with self._post({"ok": False}) as post, redirect_stderr(stderr):
            post.return_value.status_code = 500
            post.return_value.raise_for_status.side_effect = requests.HTTPError("500 Server Error")
            self._driver().error("boom")

        self.assertIn("500 Server Error", stderr.getvalue())

    def test_non_json_body_is_written_to_stderr(self):
        stderr = io.StringIO()
        with self._post({}) as post, redirect_stderr(stderr):
            post.return_value.json.side_effect = requests.JSONDecodeError("Expecting value", "<html>", 0)
            self._driver().error("boom")

        self.assertIn("Expecting value", stderr.getvalue())

    def test_missing_token_skips_request(self):
        stderr = io.StringIO()
        with self._post({"ok": True}) as post, redirect_stderr(stderr):
            self._driver(token=None).error("boom")

        post.assert_not_called()
        self.assertIn("token is not configured", stderr.getvalue())

    def test_rate_limit_skips_requests_until_retry_after(self):
        driver = self._driver()
        stderr = io.StringIO()
        with self._post({"ok": False, "error": "ratelimited"}) as post, redirect_stderr(stderr):
            post.return_value.status_code = 429
            post.return_value.headers = {"Retry-After": "5"}
            post.return_value.raise_for_status.side_effect = requests.HTTPError("429 Too Many Requests")
            with patch("fastapi_startkit.logging.drivers.LogSlackDriver.time.monotonic", return_value=100.0):
                driver.error("first")
                driver.error("second")
            with patch("fastapi_startkit.logging.drivers.LogSlackDriver.time.monotonic", return_value=105.0):
                driver.error("third")

        self.assertEqual(post.call_count, 2)
        self.assertIn("rate limited by Slack, message skipped", stderr.getvalue())

    def test_invalid_retry_after_falls_back_to_default(self):
        response = MagicMock(headers={"Retry-After": "soon"})
        self.assertEqual(self._driver().retry_after(response), LogSlackDriver.default_retry_after)

    def test_stack_channel_continues_after_slack_failure(self):
        slack = BaseChannel()
        slack.driver = self._driver()
        slack.max_level = None
        recorder = BaseChannel()
        recorder.driver = RecordingDriver()
        recorder.max_level = "debug"
        stack = StackChannel.__new__(StackChannel)
        stack.channels = [slack, recorder]

        with self._post({"ok": True}) as post, redirect_stderr(io.StringIO()):
            post.side_effect = requests.ConnectionError("refused")
            stack.error("boom")

        self.assertEqual(recorder.driver.calls, [("error", "boom")])


class SyslogDriverTest(unittest.TestCase):
    def test_levels_route_to_the_underlying_logger(self):
        with patch("fastapi_startkit.logging.drivers.LogSyslogDriver.logging.handlers.SysLogHandler"):
            driver = LogSyslogDriver(path="/dev/null")
        driver.log = MagicMock()
        driver.error("boom")
        driver.log.error.assert_called_once_with("boom")
        driver.info("ping")
        driver.log.info.assert_called_once_with("ping")
        driver.critical("halt")
        driver.log.critical.assert_called_once_with("halt")

    def test_notice_logs_at_info_level(self):
        with patch("fastapi_startkit.logging.drivers.LogSyslogDriver.logging.handlers.SysLogHandler"):
            driver = LogSyslogDriver(path="/dev/null")
        driver.log = MagicMock()
        driver.notice("heads up")
        driver.log.setLevel.assert_called_once_with(logging.INFO)
        driver.log.info.assert_called_once_with("heads up")


class TimezoneAwareLogFileTest(unittest.TestCase):
    """The daily log file name comes from get_time(), which resolves
    `logging.channels.timezone` — so the file that gets generated on disk must
    follow the application's configured timezone, not the machine/UTC clock."""

    def setUp(self):
        self.config = get_app().make("config")
        self.root_named = logging.getLogger("root")
        self._propagate = self.root_named.propagate
        self.root_named.propagate = False
        self._existing_handlers = list(self.root_named.handlers)

    def tearDown(self):
        for handler in list(self.root_named.handlers):
            if handler not in self._existing_handlers:
                self.root_named.removeHandler(handler)
                handler.close()
        self.root_named.propagate = self._propagate
        # Restore to the code's default so other tests' get_time() keeps working.
        self.config.set("logging.channels.timezone", "UTC")

    def _daily_path(self, directory, tz, fixed_instant):
        self.config.set("logging.channels.timezone", tz)
        with patch("pendulum.now", return_value=fixed_instant):
            return DailyChannel(driver="daily", path=directory).driver.path

    def test_daily_file_date_follows_configured_timezone(self):
        import os
        import tempfile

        import pendulum

        # 23:30 UTC sits on a day boundary: timezones ahead of UTC are already on
        # the next calendar day, timezones behind are still on the previous one.
        fixed = pendulum.datetime(2026, 7, 8, 23, 30, 0, tz="UTC")
        directory = tempfile.mkdtemp()

        ahead = self._daily_path(directory, "Pacific/Kiritimati", fixed)  # UTC+14
        behind = self._daily_path(directory, "Pacific/Honolulu", fixed)  # UTC-10

        # File names differ purely because of the configured timezone.
        self.assertTrue(ahead.endswith("2026-07-09.log"), ahead)
        self.assertTrue(behind.endswith("2026-07-08.log"), behind)
        self.assertNotEqual(ahead, behind)

        # And both files are actually created on disk with the tz-derived names.
        self.assertTrue(os.path.isfile(os.path.join(directory, "2026-07-09.log")))
        self.assertTrue(os.path.isfile(os.path.join(directory, "2026-07-08.log")))

    def test_get_time_reflects_configured_timezone(self):
        import pendulum

        fixed = pendulum.datetime(2026, 7, 8, 23, 30, 0, tz="UTC")
        self.config.set("logging.channels.timezone", "Pacific/Kiritimati")
        with patch("pendulum.now", return_value=fixed):
            now = BaseDriver().get_time()
        self.assertEqual(now.to_date_string(), "2026-07-09")
        self.assertEqual(now.timezone_name, "Pacific/Kiritimati")


class ChannelConstructionTest(unittest.TestCase):
    def test_terminal_channel_uses_terminal_driver(self):
        channel = TerminalChannel()
        self.assertEqual(channel.max_level, "info")
        self.assertIsInstance(channel.driver, LogTerminalDriver)

    def test_single_channel_builds_single_driver(self):
        import tempfile
        import os

        directory = tempfile.mkdtemp()
        path = os.path.join(directory, "single.log")
        try:
            channel = SingleChannel(driver="single", path=path)
            self.assertIsInstance(channel.driver, LogSingleDriver)
        finally:
            for handler in list(channel.driver.log.handlers):
                if isinstance(handler, logging.FileHandler):
                    channel.driver.log.removeHandler(handler)
                    handler.close()

    def test_daily_channel_writes_dated_file(self):
        import tempfile

        directory = tempfile.mkdtemp()
        channel = DailyChannel(driver="daily", path=directory)
        try:
            self.assertIsInstance(channel.driver, LogSingleDriver)
            self.assertTrue(channel.driver.path.endswith(".log"))
        finally:
            for handler in list(channel.driver.log.handlers):
                if isinstance(handler, logging.FileHandler):
                    channel.driver.log.removeHandler(handler)
                    handler.close()

    def test_slack_channel_builds_slack_driver(self):
        channel = SlackChannel(driver="slack")
        self.assertIsInstance(channel.driver, LogSlackDriver)

    def test_syslog_channel_builds_syslog_driver(self):
        import os
        import tempfile

        path = os.path.join(tempfile.mkdtemp(), "syslog")
        root = logging.getLogger("root")
        with patch("fastapi_startkit.logging.drivers.LogSyslogDriver.logging.handlers.SysLogHandler") as handler_cls:
            channel = SyslogChannel(driver="syslog", path=path)
        try:
            self.assertIsInstance(channel.driver, LogSyslogDriver)
            handler_cls.assert_called_once_with(address=path)
        finally:
            root.removeHandler(handler_cls.return_value)

    def test_stack_channel_collects_known_channels(self):
        channel = StackChannel(channels=["terminal"])
        self.assertEqual(len(channel.channels), 1)
        self.assertIsInstance(channel.channels[0], TerminalChannel)

    def test_stack_channel_ignores_unknown_channels(self):
        channel = StackChannel(channels=["nope-not-real"])
        self.assertEqual(channel.channels, [])

    def test_stack_channel_respects_level_thresholds(self):
        channel = StackChannel(channels=["terminal"])
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            channel.info("shown")
        self.assertIn("shown", buffer.getvalue())

        buffer = io.StringIO()
        with redirect_stdout(buffer):
            channel.debug("hidden")
        # terminal level is "info", so debug is filtered out
        self.assertEqual(buffer.getvalue(), "")


class LoggerFacadeTest(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        self._had_logger = False
        try:
            self._previous = self.app.make("logger")
            self._had_logger = True
        except Exception:
            self._previous = None
        self.channel = MagicMock()
        self.app.bind("logger", self.channel)
        Log.instance = None

    def tearDown(self):
        Log.instance = None
        if self._had_logger:
            self.app.bind("logger", self._previous)

    def test_level_methods_delegate_to_resolved_channel(self):
        Log.info("hello")
        self.channel.info.assert_called_once()
        (message,), _ = self.channel.info.call_args
        self.assertTrue(message.endswith("hello"))
        self.assertIn(" - ", message)

    def test_error_and_debug_delegate(self):
        Log.error("bad")
        Log.debug("trace")
        self.channel.error.assert_called_once()
        self.channel.debug.assert_called_once()

    def test_log_dispatches_to_named_level(self):
        with patch.object(Log, "info") as info_mock:
            Log.log("INFO", "x")
            info_mock.assert_called_once_with("x")

    def test_log_falls_back_to_error_for_unknown_level(self):
        with patch.object(Log, "error") as error_mock:
            Log.log("bogus", "x")
            error_mock.assert_called_once_with("x")

    def test_logger_info_returns_caller_location(self):
        info = Log.logger_info()
        self.assertIsInstance(info, str)
        self.assertIn(" - ", info)
        self.assertNotIn("logging/logger.py", info)


class DeprecatedLoggerTest(unittest.TestCase):
    def setUp(self):
        self.app = get_app()
        self.previous = self.app.make("logger")
        self.channel = MagicMock()
        self.app.bind("logger", self.channel)
        Log.instance = None

    def tearDown(self):
        Log.instance = None
        self.app.bind("logger", self.previous)

    def test_package_import_warns_and_returns_log(self):
        with self.assertWarnsRegex(DeprecationWarning, "Logger is deprecated; use Log instead"):
            from fastapi_startkit.logging import Logger
        self.assertIs(Logger, Log)

    def test_module_import_warns_and_returns_log(self):
        with self.assertWarnsRegex(DeprecationWarning, "use Log instead"):
            from fastapi_startkit.logging.logger import Logger
        self.assertIs(Logger, Log)

    def test_warning_points_at_the_importer(self):
        with self.assertWarns(DeprecationWarning) as caught:
            from fastapi_startkit.logging import Logger  # noqa: F401
        self.assertEqual(caught.filename, __file__)

    def test_deprecated_logger_still_logs(self):
        with self.assertWarns(DeprecationWarning):
            from fastapi_startkit.logging import Logger
        Logger.info("legacy")
        self.channel.info.assert_called_once()
        (message,), _ = self.channel.info.call_args
        self.assertTrue(message.endswith("legacy"))

    def test_deprecated_logger_is_compatible_with_log(self):
        with self.assertWarns(DeprecationWarning):
            from fastapi_startkit.logging import Logger

        class AppLog(Logger):
            pass

        self.assertTrue(issubclass(AppLog, Log))
        self.assertIsInstance(AppLog(), Log)
        self.assertIsInstance(Log(), Logger)

    def test_log_import_does_not_warn(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            from fastapi_startkit.logging import Log as Imported
        self.assertIs(Imported, Log)

    def test_logger_is_not_exported_by_star_import(self):
        import fastapi_startkit.logging as logging_package

        self.assertEqual(logging_package.__all__, ["Log", "LogProvider"])

    def test_unknown_attribute_raises(self):
        import fastapi_startkit.logging as logging_package
        import fastapi_startkit.logging.logger as logger_module

        with self.assertRaises(AttributeError):
            getattr(logging_package, "Missing")
        with self.assertRaises(AttributeError):
            getattr(logger_module, "Missing")


class LoggingManagerTest(unittest.TestCase):
    def setUp(self):
        self.root = logging.getLogger()
        self._handlers = list(self.root.handlers)

    def tearDown(self):
        for handler in list(self.root.handlers):
            if handler not in self._handlers:
                self.root.removeHandler(handler)

    def test_channel_delegates_to_channel_factory(self):
        sentinel = object()
        factory = MagicMock()
        factory.make.return_value = MagicMock(return_value=sentinel)
        manager = LoggingManager(channel_factory=factory, driver_factory=None)
        self.assertIs(manager.channel("single"), sentinel)
        factory.make.assert_called_once_with("single")

    def test_unknown_channel_raises_value_error(self):
        factory = MagicMock()
        factory.make.return_value = None
        manager = LoggingManager(channel_factory=factory)
        with self.assertRaisesRegex(ValueError, "missing"):
            manager.channel("missing")

    def test_defaults_to_the_builtin_factories(self):
        manager = LoggingManager()
        self.assertIs(manager.channel_factory, ChannelFactory)
        self.assertIs(manager.driver_factory, DriverFactory)

    def test_configure_python_logging_installs_handler_once(self):
        root = logging.getLogger()
        LoggingManager.configure_python_logging()
        LoggingManager.configure_python_logging()
        installed = [h for h in root.handlers if isinstance(h, LoggingHandler)]
        self.assertEqual(len(installed), 1)


class LoggingHandlerTest(unittest.TestCase):
    def setUp(self):
        self.root = logging.getLogger()
        self._handlers = list(self.root.handlers)

    def tearDown(self):
        for handler in list(self.root.handlers):
            if handler not in self._handlers:
                self.root.removeHandler(handler)

    def test_emit_forwards_record_to_logger(self):
        handler = LoggingHandler()
        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="kaboom",
            args=(),
            exc_info=None,
        )
        with patch("fastapi_startkit.logging.logger.Log.log") as log_mock:
            handler.emit(record)
            log_mock.assert_called_once()
            args, _ = log_mock.call_args
            self.assertEqual(args[0], "ERROR")
            self.assertIn("kaboom", args[1])

    def test_install_is_idempotent(self):
        root = logging.getLogger()
        LoggingHandler.install()
        LoggingHandler.install()
        self.assertEqual(len([h for h in root.handlers if isinstance(h, LoggingHandler)]), 1)


class MakeDirectoryTest(unittest.TestCase):
    def test_returns_false_for_existing_file(self):
        import tempfile
        import os

        fd, path = tempfile.mkstemp()
        os.close(fd)
        try:
            self.assertFalse(make_directory(path))
        finally:
            os.remove(path)

    def test_creates_missing_parent_directories(self):
        import tempfile
        import os

        base = tempfile.mkdtemp()
        target = os.path.join(base, "nested", "deep", "file.log")
        self.assertTrue(make_directory(target))
        self.assertTrue(os.path.isdir(os.path.join(base, "nested", "deep")))

    def test_returns_true_without_recreating_existing_parent(self):
        import tempfile
        import os

        base = tempfile.mkdtemp()
        target = os.path.join(base, "file.log")
        self.assertTrue(make_directory(target))
        self.assertFalse(os.path.isfile(target))


class LoggingConfigTest(unittest.TestCase):
    def test_default_channels_are_present(self):
        config = LoggingConfig()
        self.assertIn("stack", config.channels)
        self.assertIn("daily", config.channels)
        self.assertIn("terminal", config.channels)
        self.assertIsInstance(config.default, str)

    def test_channel_dataclass_defaults(self):
        self.assertEqual(config_channels.SingleChannel().driver, "single")
        self.assertEqual(config_channels.SingleChannel().level, "debug")
        self.assertEqual(config_channels.StackChannel().channels, ["daily", "terminal"])
        self.assertEqual(config_channels.DailyChannel().driver, "daily")
        self.assertEqual(config_channels.TerminalChannel().level, "info")
        self.assertEqual(config_channels.SlackChannel().driver, "slack")
        self.assertEqual(config_channels.SyslogChannel().path, "/var/run/syslog")


class ListenerTest(unittest.TestCase):
    def test_handle_logs_exception_details(self):
        logger = MagicMock()
        listener = LoggerExceptionListener(logger)
        self.assertEqual(listener.listens, ["*"])
        listener.handle(ValueError("nope"), "app.py", 42)
        logger.error.assert_called_once()
        (message,), _ = logger.error.call_args
        self.assertIn("ValueError", message)
        self.assertIn("app.py", message)
        self.assertIn("42", message)


class LogProviderTest(unittest.TestCase):
    def test_register_binds_factories_and_manager(self):
        application = get_app()
        LogProvider(application).register()
        # The container auto-resolves bound classes into instances on make().
        self.assertIsInstance(application.make("LogChannelFactory"), ChannelFactory)
        self.assertIsInstance(application.make("LogDriverFactory"), DriverFactory)
        self.assertIsInstance(application.make("LoggingManager"), LoggingManager)

    def test_register_merges_default_config(self):
        from fastapi_startkit.facades import Config

        application = get_app()
        LogProvider(application).register()
        self.assertEqual(Config.get("logging.default"), "stack")

    def test_boot_binds_and_swaps_logger_channel(self):
        application = get_app()
        provider = LogProvider(application)
        provider.register()
        config = application.make("config")
        original_default = config.get("logging.default")
        config.set("logging.default", "terminal")
        try:
            provider.boot()
            self.assertIsInstance(application.make("logger"), TerminalChannel)
            self.assertIn("logging", application.published_resources)
        finally:
            config.set("logging.default", original_default)

    def test_boot_returns_early_when_no_default_channel(self):
        mock_app = MagicMock()
        mock_app.make.return_value.get.return_value = None
        provider = LogProvider(mock_app)
        provider.boot()
        called_keys = [call.args[0] for call in mock_app.make.call_args_list if call.args]
        self.assertNotIn("LoggingManager", called_keys)
