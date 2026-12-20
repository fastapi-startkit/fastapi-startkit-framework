from pathlib import Path

from fastapi_startkit.fastapi.exceptions import HTTPExceptionHandler, ValidationExceptionHandler
from fastapi import FastAPI

from fastapi_startkit.fastapi.commands import DownCommand, ServeCommand, UpCommand
from fastapi_startkit.fastapi.config import FastAPIConfig, FastAPISettings
from fastapi_startkit.fastapi.maintenance import FileBasedMaintenanceMode, resolve_maintenance_mode
from fastapi_startkit.fastapi.middleware import (
    REQUEST_ID_HEADER,
    PreventRequestsDuringMaintenance,
    RequestLifecycleMiddleware,
)
from fastapi_startkit.support import Provider
from fastapi_startkit.validation.openapi import document_query_input


class FastAPIProvider(Provider):
    provider_key = "fastapi"

    def register(self) -> None:
        """Create a FastAPI instance and register routers."""
        config = self.resolve_config(FastAPIConfig, FastAPISettings)
        self.merge_config_from(config, self.provider_key)

        if not self.app.has("maintenance"):
            self.app.bind(
                "maintenance",
                FileBasedMaintenanceMode(Path(self.app.storage_path("framework/down"))),
            )

        fastapi = self.app._fastapi or FastAPI(title=config["title"], version="1.0.0")
        document_query_input(fastapi)

        self.app._fastapi = fastapi

    def boot(self):
        import os

        self.commands([ServeCommand, DownCommand, UpCommand])
        self._register_exception_handlers()
        self.app.add_middleware(
            PreventRequestsDuringMaintenance,
            maintenance=resolve_maintenance_mode(self.app),
        )
        self.app.add_middleware(RequestLifecycleMiddleware)

        source = os.path.abspath(os.path.join(os.path.dirname(__file__), "../config/fastapi.py"))
        self.publishes({source: "config/fastapi.py"})

    def _register_exception_handlers(self):
        """Wire exception_manager as a catch-all handler for all exceptions."""
        from fastapi.exceptions import RequestValidationError
        from starlette.exceptions import HTTPException

        from fastapi_startkit.exceptions import HttpException, ValidationException

        exception_manager = self.app.exception_manager
        exception_manager.register_handler(Exception, HTTPExceptionHandler())
        exception_manager.register_handler(HTTPException, HTTPExceptionHandler())
        exception_manager.register_handler(RequestValidationError, ValidationExceptionHandler())
        exception_manager.register_handler(ValidationException, ValidationExceptionHandler())

        async def handler(request, exc):
            response = await exception_manager.handle(exc, {"request": request})

            # Starlette promotes the bare-Exception handler onto ServerErrorMiddleware,
            # which sits outside RequestLifecycleMiddleware — so that middleware never
            # sees the response built here and can't stamp the header itself. Stamp it
            # here instead, for every exception path this handler covers.
            request_id = getattr(request.state, "request_id", None)
            if request_id:
                response.headers.setdefault(REQUEST_ID_HEADER, request_id)

            return response

        # FastAPI registers its own handlers for these two types internally,
        # so they must be overridden explicitly
        self.app.fastapi.add_exception_handler(HTTPException, handler)
        self.app.fastapi.add_exception_handler(HttpException, handler)
        self.app.fastapi.add_exception_handler(RequestValidationError, handler)
        self.app.fastapi.add_exception_handler(Exception, handler)
