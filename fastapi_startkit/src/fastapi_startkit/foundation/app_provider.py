from pathlib import Path

from fastapi_startkit.config import AppConfigProtocol
from fastapi_startkit.console.db_install_command import DbInstallCommand
from fastapi_startkit.console.publish_command import PublishCommand
from fastapi_startkit.console.queue_install_command import QueueInstallCommand
from fastapi_startkit.support import Provider


class AppProvider(Provider):
    def register(self) -> None:
        self.app.bind(AppConfigProtocol, self.app.config)
        self.app.bind(type(self.app.config), self.app.config)

    def boot(self) -> None:
        self.publishes({Path(__file__).resolve().parent.parent.joinpath("config/app.py"): "config/app.py"})
        self.commands([PublishCommand, DbInstallCommand, QueueInstallCommand])
