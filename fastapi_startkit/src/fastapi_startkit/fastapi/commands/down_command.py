import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast, override

from cleo.helpers import option

from fastapi_startkit.console.command import Command
from fastapi_startkit.container import Container
from fastapi_startkit.fastapi.maintenance import MaintenanceMode, resolve_maintenance_mode

if TYPE_CHECKING:
    from fastapi_startkit.application import Application


class DownCommand(Command):
    name = "down"
    description = "Put the application into maintenance / demo mode."

    options = [
        option(
            "redirect",
            None,
            flag=False,
            default=None,
            description="The path that users should be redirected to",
        ),
        option(
            "render",
            None,
            flag=False,
            default=None,
            description="The file path of an HTML view to render during maintenance mode",
        ),
        option(
            "retry",
            None,
            flag=False,
            default=None,
            description="The number of seconds after which the request may be retried",
        ),
        option(
            "refresh",
            None,
            flag=False,
            default=None,
            description="The number of seconds after which the browser may refresh",
        ),
        option(
            "secret",
            None,
            flag=False,
            default=None,
            description="The secret phrase that may be used to bypass maintenance mode",
        ),
        option(
            "with-secret",
            None,
            flag=True,
            description="Generate a random secret phrase that may be used to bypass maintenance mode",
        ),
        option(
            "status",
            None,
            flag=False,
            default="503",
            description="The status code that should be used when returning the maintenance mode response",
        ),
    ]

    def _resolve_app(self) -> "Application[Any]":
        if hasattr(self, "container") and self.container is not None:
            return self.container
        return cast("Application[Any]", Container.instance())

    def _maintenance(self) -> MaintenanceMode:
        return resolve_maintenance_mode(self._resolve_app())

    def _parse_int_option(self, name: str, *, min_value: int = 1, max_value: int | None = None) -> int | None:
        raw = self.option(name)
        if raw is None:
            return None
        try:
            parsed = int(raw)
        except (TypeError, ValueError):
            raise ValueError(f"Invalid --{name} value '{raw}'. Expected an integer.")
        if parsed < min_value or (max_value is not None and parsed > max_value):
            bounds = f"between {min_value} and {max_value}" if max_value is not None else f">= {min_value}"
            raise ValueError(f"Invalid --{name} value '{raw}'. Expected an integer {bounds}.")
        return parsed

    def _read_render_template(self) -> str | None:
        render_path = self.option("render")
        if not render_path:
            return None
        path = Path(render_path)
        if not path.is_absolute():
            path = self._resolve_app().base_path / path
        if not path.is_file():
            raise FileNotFoundError(f"Maintenance view file not found: {path}")
        return path.read_text(encoding="utf-8")

    def _resolve_secret(self) -> str | None:
        secret = self.option("secret")
        if secret is not None:
            normalized = str(secret).strip("/")
            if not normalized:
                raise ValueError("Invalid --secret value. Secret must contain non-slash characters.")
            return str(secret)
        if self.option("with-secret"):
            return str(uuid.uuid4())
        return None

    @override
    def handle(self) -> int:
        maintenance = self._maintenance()
        if maintenance.active():
            self.line("<info>Application is already down.</info>")
            return 0

        try:
            status = self._parse_int_option("status", min_value=100, max_value=599)
            retry = self._parse_int_option("retry", min_value=1)
            refresh = self._parse_int_option("refresh", min_value=1)
            template = self._read_render_template()
            secret = self._resolve_secret()
        except (ValueError, FileNotFoundError) as exc:
            self.line_error(str(exc), style="error")
            return 1

        payload: dict[str, Any] = {
            "time": int(time.time()),
            "status": status if status is not None else 503,
            "retry": retry,
            "refresh": refresh,
            "secret": secret,
            "redirect": self.option("redirect"),
            "template": template,
        }

        maintenance.activate(payload)
        self.line("<info>Application is now in maintenance mode.</info>")
        if secret:
            self.line(f"<comment>You may bypass maintenance mode via secret phrase: {secret}</comment>")

        return 0
