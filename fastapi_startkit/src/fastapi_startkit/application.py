import os
import shlex
import warnings
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, Generic, TypeVar, cast

from .config import AppConfig, AppConfigProtocol
from .configuration.providers import ConfigurationProvider
from .container import Container
from .events import EventServiceProvider
from .environment.environment import Environment
from .foundation.app_provider import AppProvider
from .support.config import ensure_config
from .support.providers.provider import Provider

if TYPE_CHECKING:
    from fastapi import FastAPI, APIRouter
    from fastapi_startkit.console.command import Command

from fastapi_startkit.exceptions import ExceptionHandler


def app() -> "Container":
    return Container.instance()


AppSettings = AppConfigProtocol
TConfig = TypeVar("TConfig", bound=AppConfigProtocol)


class Application(Container, Generic[TConfig]):
    DEFAULT_PROVIDERS: list[type[Provider]] = [
        ConfigurationProvider,
        EventServiceProvider,
    ]

    def __init__(
        self,
        base_path: str | Path | None = None,
        env: str | None = None,
        providers: Sequence[type[Provider] | tuple[type[Provider], object] | Provider] | None = None,
        config: type[TConfig] | None = None,
        exception_handler: type[ExceptionHandler] | None = None,
        fastapi: "FastAPI | None" = None,
    ):
        super().__init__()

        if env is not None:
            warnings.warn(
                "Application(env=...) is deprecated and will be removed in 1.0. "
                "Set the APP_ENV environment variable or pass --env on the command line instead.",
                DeprecationWarning,
                stacklevel=2,
            )

        self.base_path: Path = Path(base_path) if base_path else Path(os.getcwd())
        self.env: str | None = env
        self.providers: list[type[Provider] | tuple[type[Provider], object] | Provider] = []
        self.published_resources: dict[str, dict[str | Path, str]] = {}
        self.commands: list["Command | type[Command]"] = []
        self._config: Callable[[], TConfig] = config or cast(Callable[[], TConfig], AppConfig)
        self._config_instance: TConfig | None = None
        self._exception_handler_class: type[ExceptionHandler] = exception_handler or ExceptionHandler
        self.exception_manager: ExceptionHandler

        # Set global singleton
        Container.set_instance(self)

        self.configure_exception_handler()

        # Boot application
        self.resolve_environment()
        self.configure_config()
        self.providers = [*self.DEFAULT_PROVIDERS, (AppProvider, self._config_instance), *(providers or [])]
        self.configure_paths()
        self._fastapi: "FastAPI | None" = fastapi
        self.register_providers()
        self.load_providers()

    def set_environment(self, env: str):
        self.env = env
        return self

    def load_environment(self):
        assert self.env is not None
        Environment.pin("APP_ENV", self.env)
        Environment.load_base(base_path=self.base_path)
        Environment.load(self.env, base_path=self.base_path)
        return self

    def configure_exception_handler(self):
        self.exception_manager = self._exception_handler_class(application=self)
        self.exception_manager.register()
        self.exception_manager.install()
        self.bind("exception_manager", self.exception_manager)

    def register_providers(self):
        providers: list[type[Provider] | tuple[type[Provider], object] | Provider] = []
        for provider_data in self.providers:
            if isinstance(provider_data, Provider):
                providers.append(provider_data)
                continue
            config: object = {}
            if isinstance(provider_data, tuple):
                provider_class, config = provider_data

                if callable(config):
                    config = config()
            else:
                provider_class = provider_data

            provider = provider_class(self, config=config)
            if callable(getattr(provider, "config", None)):
                provider.config()
            provider.register()
            providers.append(provider)

        self.providers = providers
        return self

    def load_providers(self):
        for provider in self.providers:
            if isinstance(provider, Provider):
                self.resolve(provider.boot)
        return self

    def use_fastapi(self, fastapi: "FastAPI"):
        warnings.warn(
            "Application.use_fastapi() is deprecated and will be removed in 1.0. "
            "Routes and middleware that providers attached to the previous FastAPI instance are lost "
            "when it is swapped. Pass the instance with Application(fastapi=...) instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        self._fastapi = fastapi
        return self

    def use_base_path(self, path: str):
        return self.base_path / path

    def storage_path(self, path: str = "") -> str:
        return str(self.base_path / "storage" / path)

    def public_path(self, path: str = "") -> str:
        return str(self.base_path / "public" / path)

    def get(self, path: str, **kwargs) -> Callable:
        return self.fastapi.get(path, **kwargs)

    def post(self, path: str, **kwargs) -> Callable:
        return self.fastapi.post(path, **kwargs)

    def put(self, path: str, **kwargs) -> Callable:
        return self.fastapi.put(path, **kwargs)

    def delete(self, path: str, **kwargs) -> Callable:
        return self.fastapi.delete(path, **kwargs)

    def patch(self, path: str, **kwargs) -> Callable:
        return self.fastapi.patch(path, **kwargs)

    def options(self, path: str, **kwargs) -> Callable:
        return self.fastapi.options(path, **kwargs)

    def head(self, path: str, **kwargs) -> Callable:
        return self.fastapi.head(path, **kwargs)

    def trace(self, path: str, **kwargs) -> Callable:
        return self.fastapi.trace(path, **kwargs)

    # Include routers
    def include_router(self, router: "APIRouter", **kwargs):
        self.fastapi.include_router(router, **kwargs)
        return self

    # Add middleware
    def add_middleware(self, middleware_class: type[Any], **options: Any):
        self.fastapi.add_middleware(middleware_class, **options)
        return self

    # Add event handlers (startup/shutdown)
    def add_event_handler(self, event_type: str, func: Callable[..., Any]):
        self.fastapi.add_event_handler(event_type, func)
        return self

    # Mount sub-apps
    def mount(self, path: str, app_instance: "FastAPI", **kwargs):
        self.fastapi.mount(path, app_instance, **kwargs)
        return self

    # Add custom exception handlers
    def add_exception_handler(self, exc_class_or_status_code: Any, handler: Callable[..., Any]):
        self.fastapi.add_exception_handler(exc_class_or_status_code, handler)
        return self

    @property
    def fastapi(self) -> "FastAPI":
        if self._fastapi is None:
            try:
                from fastapi import FastAPI
            except ImportError:
                raise RuntimeError("FastAPI is not installed. Install it with: pip install fastapi")
            warnings.warn(
                "Implicitly creating a FastAPI instance is deprecated and will be removed in 1.0. "
                "Pass one with Application(fastapi=...) or register FastAPIProvider.",
                DeprecationWarning,
                stacklevel=2,
            )
            self._fastapi = FastAPI()
        # Making the type hint work
        assert self._fastapi is not None
        return self._fastapi

    def __call__(self, *args, **kwargs):
        return self.fastapi

    def resolve_environment(self):
        self.env = Environment.resolve_environment(base_path=self.base_path, env=self.env)
        self.load_environment()

    def is_debug(self) -> bool:
        return (
            hasattr(self, "_config_instance")
            and self._config_instance is not None
            and getattr(self._config_instance, "debug", False)
        )

    def is_testing(self) -> bool:
        return self.env == "testing"

    def configure_config(self):
        instance = self._config()
        ensure_config("Application", instance, AppConfigProtocol)
        self._config_instance = instance

    @property
    def config(self) -> TConfig:
        # configure_config() runs during __init__, so this is always populated.
        assert self._config_instance is not None
        return self._config_instance

    def configure_paths(self):
        self.bind("config.location", self.base_path / "config")

    def use_config_path(self, path: str | None = None):
        self.bind("config.location", path)

        return self

    def use_storage_path(self, path: str | None = None):
        self.bind("storage.location", path)

        return self

    def add_commands(self, commands: Sequence["Command | type[Command]"]):
        self.commands.extend(commands)

    def handle_command(self) -> int:
        from fastapi_startkit.console import ConsoleApplication

        return ConsoleApplication(self).handle()

    def run(self, command: str, args: "str | list[str] | None" = None) -> int:
        from cleo.io.inputs.string_input import StringInput

        from fastapi_startkit.console import ConsoleApplication

        if isinstance(args, (list, tuple)):
            args = shlex.join(str(arg) for arg in args)

        command_line = f"{command} {args}".strip() if args else command

        console = ConsoleApplication(self)
        console.auto_exits(False)

        console.find(command)

        return console.run(StringInput(command_line))
