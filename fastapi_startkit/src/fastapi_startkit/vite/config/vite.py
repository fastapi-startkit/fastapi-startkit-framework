from typing import Protocol, runtime_checkable
from fastapi_startkit.configuration import Config
from dataclasses import dataclass


@dataclass
class ViteConfig(Config):
    public_path: str = "public"
    build_directory: str = "build"
    hot_file: str = "hot"
    manifest_filename: str = "manifest.json"
    asset_url: str = ""
    static_url: str = "/build"
    mount_static: bool = True
    template: bool = True
    templates_directory: str = "resources/templates"


@runtime_checkable
class ViteSettings(Protocol):
    @property
    def public_path(self) -> str: ...

    @property
    def build_directory(self) -> str: ...

    @property
    def hot_file(self) -> str: ...

    @property
    def manifest_filename(self) -> str: ...

    @property
    def asset_url(self) -> str: ...

    @property
    def static_url(self) -> str: ...

    @property
    def mount_static(self) -> bool: ...

    @property
    def template(self) -> bool: ...

    @property
    def templates_directory(self) -> str: ...
