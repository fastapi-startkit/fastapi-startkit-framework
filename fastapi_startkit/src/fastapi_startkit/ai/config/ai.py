from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from fastapi_startkit.configuration import Config


@runtime_checkable
class AIConfig(Protocol):
    @property
    def default(self) -> str: ...

    @property
    def default_image(self) -> str: ...

    @property
    def default_audio(self) -> str: ...

    @property
    def default_transcribe(self) -> str: ...

    @property
    def default_embeddings(self) -> str: ...

    @property
    def providers(self) -> Mapping[str, Config]: ...
