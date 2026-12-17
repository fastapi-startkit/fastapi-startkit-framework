from typing import Protocol, runtime_checkable


@runtime_checkable
class AppConfigProtocol(Protocol):
    name: str
    env: str
    debug: bool
    timezone: str
