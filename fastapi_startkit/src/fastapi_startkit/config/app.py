from typing import Protocol, runtime_checkable


@runtime_checkable
class AppConfig(Protocol):
    name: str
    environment: str
    debug: bool
    timezone: str
