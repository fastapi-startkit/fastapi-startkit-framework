from typing import TYPE_CHECKING, Any, cast, override

from fastapi_startkit.console.command import Command
from fastapi_startkit.container import Container
from fastapi_startkit.fastapi.maintenance import MaintenanceMode, resolve_maintenance_mode

if TYPE_CHECKING:
    from fastapi_startkit.application import Application


class UpCommand(Command):
    name = "up"
    description = "Bring the application out of maintenance mode."

    def _resolve_app(self) -> "Application[Any]":
        if hasattr(self, "container") and self.container is not None:
            return self.container
        return cast("Application[Any]", Container.instance())

    def _maintenance(self) -> MaintenanceMode:
        return resolve_maintenance_mode(self._resolve_app())

    @override
    def handle(self) -> int:
        maintenance = self._maintenance()
        if not maintenance.active():
            self.line("<info>Application is not in maintenance mode.</info>")
            return 0

        maintenance.deactivate()
        self.line("<info>Application is now live.</info>")
        return 0
