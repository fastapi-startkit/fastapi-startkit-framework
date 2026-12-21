from __future__ import annotations

from pathlib import Path
from typing import override

from fastapi_startkit.ai.config.ai import AIConfig
from fastapi_startkit.ai.config.default import AIConfig as DefaultAIConfig
from fastapi_startkit.support import Provider


class AIProvider(Provider):
    provider_key = "ai"

    @override
    def config(self) -> AIConfig:
        return self.validate_config(AIConfig, self._config or DefaultAIConfig())

    @override
    def register(self) -> None:
        pass

    @override
    def boot(self) -> None:
        self.publishes({Path(__file__).resolve().parent.parent.joinpath("config/default.py"): "config/ai.py"})
