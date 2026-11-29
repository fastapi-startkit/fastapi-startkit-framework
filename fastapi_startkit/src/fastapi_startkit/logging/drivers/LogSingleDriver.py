import logging
from .BaseDriver import BaseDriver


class LogSingleDriver(BaseDriver):
    def __init__(self, *args, path: str, max_level: str | None = None, **kwargs):
        self.max_level = max_level
        self.path = path
        self.log = logging.getLogger("root")

        self.handler = logging.FileHandler(self.path, "a")
        formatter = logging.Formatter("{} - %(levelname)s - %(message)s".format(self.get_time().to_datetime_string()))

        self.handler.setFormatter(formatter)
        self.log.addHandler(self.handler)

    def change_format(self, changed_format):
        for hdlr in self.log.handlers[:]:  # remove all old handlers
            self.log.removeHandler(hdlr)
        self.handler.close()

        self.handler = logging.FileHandler(self.path, "a")
        formatter = logging.Formatter(changed_format)

        self.handler.setFormatter(formatter)

        self.log.addHandler(self.handler)

    def emergency(self, message, *args, **kwargs):
        self.log.setLevel(logging.CRITICAL)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "EMERGENCY"))
        return self.log.critical(message)

    def alert(self, message, *args, **kwargs):
        self.log.setLevel(logging.CRITICAL)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "ALERT"))
        return self.log.critical(message)

    def critical(self, message, *args, **kwargs):
        self.log.setLevel(logging.CRITICAL)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "CRITICAL"))
        return self.log.critical(message)

    def error(self, message, *args, **kwargs):
        self.log.setLevel(logging.ERROR)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "ERROR"))
        return self.log.error(message)

    def warning(self, message, *args, **kwargs):
        self.log.setLevel(logging.WARNING)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "WARNING"))
        return self.log.warning(message)

    def notice(self, message, *args, **kwargs):
        self.log.setLevel(logging.INFO)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "NOTICE"))
        return self.log.info(message)

    def info(self, message, *args, **kwargs):
        self.log.setLevel(logging.INFO)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "INFO"))
        return self.log.info(message)

    def debug(self, message, *args, **kwargs):
        self.log.setLevel(logging.DEBUG)
        self.change_format("{} - {} - %(message)s".format(self.get_time().to_datetime_string(), "DEBUG"))
        return self.log.debug(message)
