from collections.abc import Mapping
from typing import Protocol, runtime_checkable
from fastapi_startkit.configuration import Config
from dataclasses import dataclass, field
from fastapi_startkit.environment import env
from fastapi_startkit.storage import LocalDiskConfig, S3Config, PublicDiskConfig


@dataclass
class StorageConfig(Config):
    default: str = env("FILESYSTEM_DISK", "local")

    disks: dict[str, Config] = field(
        default_factory=lambda: {
            "local": LocalDiskConfig(
                root=env("FILESYSTEM_DISK_ROOT", "storage"),
            ),
            "public": PublicDiskConfig(
                root=env("FILESYSTEM_PUBLIC_DISK_ROOT", "storage/app/public"),
                url=env("FILESYSTEM_PUBLIC_DISK_URL", "/storage"),
            ),
            "s3": S3Config(
                key=env("AWS_ACCESS_KEY_ID", "", cast=False),
                secret=env("AWS_SECRET_ACCESS_KEY", "", cast=False),
                region=env("AWS_DEFAULT_REGION", "", cast=False),
                bucket=env("AWS_BUCKET", "", cast=False),
                url=env("AWS_URL", "", cast=False),
                endpoint=env("AWS_ENDPOINT", "", cast=False),
            ),
        }
    )


@runtime_checkable
class StorageSettings(Protocol):
    @property
    def default(self) -> str: ...

    @property
    def disks(self) -> Mapping[str, Config]: ...
