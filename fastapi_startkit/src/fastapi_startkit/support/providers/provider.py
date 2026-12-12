from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi_startkit.support import Str
from fastapi_startkit.support.config.ensure import ensure_config, protocol_members
from fastapi_startkit.support.dataclass import Dataclass

if TYPE_CHECKING:
    from fastapi_startkit.application import Application
    from fastapi_startkit.config import AppConfig


class Provider:
    provider_key: str = ""

    def __init__(self, application: "Application[AppConfig]", config: dict[str, Any] | None = None):
        self.app: "Application[AppConfig]" = application
        self.config = config or {}

        if not self.provider_key:
            self.provider_key = str(Str.of(self.__class__.__name__).trim("ServiceProvider").trim("Provider").slugify())

    def register(self) -> None:
        pass

    def boot(self) -> None:
        pass

    def resolve_config(self, default: Callable[[], object], settings: type | None = None) -> dict[str, Any]:
        user_config = Dataclass.to_dict(self.config)
        if settings is not None:
            self.ensure_settings_shape(user_config, settings)
        default_config = Dataclass.to_dict(default())

        return {**default_config, **user_config}

    def ensure_settings_shape(self, user_config: Any, settings: type) -> None:
        if not user_config:
            return
        members = protocol_members(settings)
        provided = user_config if isinstance(user_config, dict) else {}
        if not provided.keys() & set(members):
            raise TypeError(
                f"{type(self).__name__} requires {settings.__name__}; expected a dataclass, model or dict "
                f"providing some of: {', '.join(members)}"
            )

    def validate_config[T](self, protocol: type[T]) -> T:
        config = ensure_config(type(self).__name__, self.config, protocol)
        entry = Dataclass.to_dict(config)
        if not isinstance(entry, dict):
            entry = {name: Dataclass.to_dict(getattr(config, name)) for name in protocol_members(protocol)}
        self.merge_config_from(entry, self.provider_key)
        self.app.bind(protocol, config)
        if type(config) not in (dict, protocol):
            self.app.bind(type(config), config)
        return config

    def merge_config_from(self, source: str | dict, provider_key: str) -> None:
        self.app.make("config").merge_with(provider_key, source)

    def publishes(self, resources: dict[str | Path, str], tag: str | None = None) -> None:
        self.app.published_resources.setdefault(self.provider_key, {}).update(resources)

    def commands(self, commands: list) -> None:
        self.app.add_commands(commands)
