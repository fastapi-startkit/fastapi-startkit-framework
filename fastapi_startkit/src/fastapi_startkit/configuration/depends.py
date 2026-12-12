from typing import TypeVar, cast

from fastapi_startkit.configuration.config import Config

T = TypeVar("T")


def Depends(config_class: type[T]) -> T:
    from fastapi import Depends as FastAPIDepends

    return cast(T, FastAPIDepends(lambda: Config.resolve(config_class)))
