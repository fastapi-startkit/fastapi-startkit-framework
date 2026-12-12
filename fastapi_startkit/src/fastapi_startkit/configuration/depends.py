from functools import cache
from typing import Any, TypeVar, cast

from fastapi_startkit.configuration.config import Config

T = TypeVar("T")


@cache
def _dependency_marker() -> type:
    from fastapi.params import Depends as DependsMarker

    class ConfigDependency(DependsMarker):
        def __init__(self, config_class: type):
            super().__init__(dependency=lambda: Config.resolve(config_class))
            self.__dict__["_config_class"] = config_class

        def __getattr__(self, name: str) -> Any:
            if name.startswith("_"):
                raise AttributeError(name)
            return getattr(Config.resolve(self.__dict__["_config_class"]), name)

    return ConfigDependency


def Depends(config_class: type[T]) -> T:
    try:
        marker = _dependency_marker()
    except ImportError:
        return Config.resolve(config_class)
    return cast(T, marker(config_class))
