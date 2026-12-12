from typing import Any, TypeVar

T = TypeVar("T")


class Config:
    @staticmethod
    def instance():
        from fastapi_startkit.application import app

        return app().make("config")

    @staticmethod
    def get(path: str, default: Any = None) -> Any:
        return Config.instance().get(path, default)

    @staticmethod
    def resolve(config_class: type[T]) -> T:
        from fastapi_startkit.application import app

        container = app()
        if config_class in container.objects or config_class in container.swaps:
            return container.make(config_class)
        if not getattr(config_class, "_is_protocol", False) and container.has(config_class):
            return container.make(config_class)
        return config_class()

    @staticmethod
    def set(path: str, value: Any) -> None:
        Config.instance().set(path, value)

    @staticmethod
    def has(path: str) -> bool:
        return Config.instance().has(path)

    @staticmethod
    def all() -> dict:
        return Config.instance().all()
