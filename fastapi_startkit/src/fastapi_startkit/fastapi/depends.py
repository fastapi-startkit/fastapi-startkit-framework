from typing import TypeVar, cast

from fastapi import Depends as FastAPIDepends

T = TypeVar("T")


def Depends(config_class: type[T]) -> T:
    def resolve() -> T:
        from fastapi_startkit.application import app

        return app().make(config_class)

    return cast(T, FastAPIDepends(resolve))
