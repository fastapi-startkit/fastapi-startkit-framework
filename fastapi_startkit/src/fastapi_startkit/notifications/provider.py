from pathlib import Path
from typing import Any

from fastapi_startkit.support import Provider

from .channels import BroadcastChannel, DatabaseChannel, MailChannel
from .commands import MakeNotificationCommand
from .config import NotificationConfig, NotificationSettings
from .manager import ChannelManager

MIGRATION = "2026_11_06_000000_create_notifications_table.py"


class NotificationProvider(Provider):
    provider_key = "notifications"

    def register(self) -> None:
        config = self.resolve_config(NotificationConfig, NotificationSettings)
        self.merge_config_from(config, self.provider_key)
        manager = ChannelManager(config)
        manager.extend("mail", lambda: MailChannel(lambda: self.require("mail", "MailProvider")))
        manager.extend("database", lambda: DatabaseChannel(lambda: self.connection(config), config["table"]))
        manager.extend("broadcast", lambda: BroadcastChannel(lambda: self.require("broadcasting", "ReverbProvider")))
        self.app.bind("notification", manager)

    def connection(self, config: dict[str, Any]) -> Any:
        return self.require("db", "DatabaseProvider").connection(config.get("connection"))

    def require(self, key: str, provider: str) -> Any:
        if not self.app.has(key):
            raise RuntimeError(f"Notifications through [{key}] require {provider} to be registered.")
        return self.app.make(key)

    def boot(self) -> None:
        self.commands([MakeNotificationCommand])
        directory = Path(__file__).resolve().parent
        self.publishes(
            {
                directory / "config" / "__init__.py": "config/notifications.py",
                directory / "migrations" / MIGRATION: f"databases/migrations/{MIGRATION}",
            }
        )
