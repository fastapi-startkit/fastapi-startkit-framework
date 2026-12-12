from fastapi_startkit.console.db_install_command import DbInstallCommand
from fastapi_startkit.console.publish_command import PublishCommand
from fastapi_startkit.console.queue_install_command import QueueInstallCommand
from fastapi_startkit.support import Provider


class AppProvider(Provider):
    def register(self) -> None:
        pass

    def boot(self) -> None:
        self.commands([PublishCommand, DbInstallCommand, QueueInstallCommand])
