from pathlib import Path
from typing import override

from fastapi_startkit.config.app import AppConfig
from fastapi_startkit.console.db_install_command import DbInstallCommand
from fastapi_startkit.console.publish_command import PublishCommand
from fastapi_startkit.console.queue_install_command import QueueInstallCommand
from fastapi_startkit.support import Provider


class AppProvider(Provider):
    @override
    def config(self) -> AppConfig:
        return self.validate_config(AppConfig, self._config)

    @override
    def register(self) -> None:
        pass

    @override
    def boot(self) -> None:
        self.publishes({Path(__file__).resolve().parent.parent.joinpath("config/default.py"): "config/app.py"})
        self.commands([PublishCommand, DbInstallCommand, QueueInstallCommand])
