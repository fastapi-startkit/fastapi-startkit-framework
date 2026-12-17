from collections.abc import Callable, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

from fastapi_startkit.support import Str
from fastapi_startkit.support.config.ensure import ensure_config, protocol_members
from fastapi_startkit.support.dataclass import Dataclass

if TYPE_CHECKING:
    from fastapi_startkit.application import Application, AppConfigProtocol

_UNSET = object()


class Provider:
    provider_key: str = ""

    def __init__(self, application: "Application[AppConfigProtocol]", config: Any = None):
        self.app: "Application[AppConfigProtocol]" = application
        self._config: Any = config or {}

        if not self.provider_key:
            self.provider_key = str(Str.of(self.__class__.__name__).trim("ServiceProvider").trim("Provider").slugify())

    def config(self) -> Any:
        return None

    def register(self) -> None:
        pass

    def boot(self) -> None:
        pass

    def resolve_config(self, default: Callable[[], object], settings: type | None = None) -> dict[str, Any]:
        user_config = Dataclass.to_dict(self._config)
        if settings is not None:
            self.ensure_settings_shape(user_config, settings)
        default_instance = default()
        default_config = (
            Dataclass.to_dict(vars(default_instance))
            if isinstance(default_instance, SimpleNamespace)
            else Dataclass.to_dict(default_instance)
        )

        if settings is not None and self.app is not None:
            bound = self._build_settings_binding(default_instance, user_config, settings)
            self.app.bind(settings, bound)
            if type(bound) not in (dict, settings, SimpleNamespace):
                self.app.bind(type(bound), bound)

        return {**default_config, **user_config}

    def _build_settings_binding(self, default_instance: object, user_config: dict[str, Any], settings: type) -> object:
        default_obj = SimpleNamespace(**default_instance) if isinstance(default_instance, Mapping) else default_instance
        if not user_config:
            return default_obj
        if isinstance(self._config, settings):
            return self._config
        base_attrs = {
            name: getattr(default_obj, name) for name in protocol_members(settings) if hasattr(default_obj, name)
        }
        if isinstance(self._config, Mapping):
            overrides = dict(self._config)
        else:
            overrides = {key: getattr(self._config, key) for key in user_config if hasattr(self._config, key)}
        return SimpleNamespace(**{**base_attrs, **overrides})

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
            entry = {name: Dataclass.to_dict(getattr(validated, name)) for name in protocol_members(protocol)}
        self.merge_config_from(entry, self.provider_key)
        self.app.bind(protocol, validated)
        if type(validated) not in (dict, protocol):
            self.app.bind(type(validated), validated)
        return validated

    def merge_config_from(self, source: str | dict, provider_key: str) -> None:
        self.app.make("config").merge_with(provider_key, source)

    def publishes(self, resources: Mapping[str | Path, str], tag: str | None = None) -> None:
        self.app.published_resources.setdefault(self.provider_key, {}).update(resources)

    def commands(self, commands: list) -> None:
        self.app.add_commands(commands)
