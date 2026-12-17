from collections.abc import Callable, Mapping, Sequence
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi_startkit.support import Str
from fastapi_startkit.support.config.ensure import ensure_config, protocol_members
from fastapi_startkit.support.dataclass import Dataclass

if TYPE_CHECKING:
    from fastapi_startkit.application import Application
    from fastapi_startkit.config import AppConfig
    from fastapi_startkit.console.command import Command

_UNSET = object()


class Provider:
    provider_key: str = ""

    def __init__(
        self,
        application: "Application[AppConfig]",
        config: dict[str, Any] | object = None,
    ):
        self.app: "Application[AppConfig]" = application
        self._config: dict[str, Any] | object = config or {}

        if not self.provider_key:
            self.provider_key = str(
                Str.of(self.__class__.__name__)
                .trim("ServiceProvider")
                .trim("Provider")
                .slugify()
            )

    def config(self) -> object:
        return None

    def register(self) -> None:
        pass

    def boot(self) -> None:
        pass

    def _register_config(self) -> None:
        if not callable(getattr(self, "config", None)):
            return
        config = self.config()
        if config is not None and self.app is not None and type(config) not in (dict, config):
            self.app.bind(type(config), config)

    def resolve_config(
        self, default: Callable[[], object], settings: type | None = None
    ) -> dict[str, Any]:
        user_config = Dataclass.to_dict(self._config)
        if settings is not None:
            self.ensure_settings_shape(user_config, settings)
        default_instance = default()
        default_config = Dataclass.to_dict(default_instance)

        if settings is not None and self.app is not None:
            bound = self._resolve_settings_instance(
                default_instance, user_config, settings
            )
            if bound is not None:
                self.app.bind(settings, bound)
                if not isinstance(bound, dict):
                    self.app.bind(type(bound), bound)

        return {**default_config, **user_config}

    def _resolve_settings_instance(
        self, default_instance: object, user_config: dict[str, Any], settings: type
    ) -> object | None:
        if not user_config:
            return default_instance
        if isinstance(self._config, settings):
            return self._config
        if is_dataclass(default_instance) and not isinstance(default_instance, type):
            field_names = {f.name for f in fields(default_instance) if f.init}
            if isinstance(self._config, Mapping):
                overrides = {k: v for k, v in self._config.items() if k in field_names}
            else:
                overrides = {
                    k: getattr(self._config, k)
                    for k in field_names
                    if hasattr(self._config, k)
                }
            return replace(default_instance, **overrides)
        return None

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

    def validate_config[T](self, protocol: type[T], config: Any = _UNSET) -> T:
        source = self._config if config is _UNSET else config
        validated = ensure_config(type(self).__name__, source, protocol)
        entry = Dataclass.to_dict(validated)
        if not isinstance(entry, dict):
            entry = {
                name: Dataclass.to_dict(getattr(validated, name))
                for name in protocol_members(protocol)
            }
        self.merge_config_from(entry, self.provider_key)
        self.app.bind(protocol, validated)
        if type(validated) not in (dict, protocol):
            self.app.bind(type(validated), validated)
        return validated

    def merge_config_from(self, source: str | dict[str, Any], provider_key: str) -> None:
        self.app.make("config").merge_with(provider_key, source)

    def publishes(
        self, resources: Mapping[str | Path, str], tag: str | None = None
    ) -> None:
        self.app.published_resources.setdefault(self.provider_key, {}).update(resources)

    def commands(self, commands: Sequence["Command | type[Command]"]) -> None:
        self.app.add_commands(commands)
