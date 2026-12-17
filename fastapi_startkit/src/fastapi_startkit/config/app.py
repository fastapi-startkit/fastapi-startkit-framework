from dataclasses import dataclass

from fastapi_startkit.environment import env


@dataclass
class AppConfig:
    name: str = env("APP_NAME", "FastAPI starter kit")
    environment: str = env("APP_ENV", "development")
    debug: bool = env("APP_DEBUG", True)
    timezone: str = env("APP_TIMEZONE", "UTC")
