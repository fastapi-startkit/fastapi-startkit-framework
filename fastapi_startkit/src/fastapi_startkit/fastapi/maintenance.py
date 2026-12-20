import base64
import hashlib
import hmac
import json
import os
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol, cast, runtime_checkable

if TYPE_CHECKING:
    from fastapi_startkit.application import Application

MAINTENANCE_BYPASS_COOKIE_NAME = "fastapi_startkit_maintenance"
MAINTENANCE_BYPASS_COOKIE_TTL = 43200


@runtime_checkable
class MaintenanceMode(Protocol):
    def activate(self, payload: dict[str, Any]) -> None: ...

    def deactivate(self) -> None: ...

    def active(self) -> bool: ...

    def data(self) -> dict[str, Any]: ...


class FileBasedMaintenanceMode:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def activate(self, payload: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(payload)
        fd, temp_path = tempfile.mkstemp(dir=self.path.parent, prefix=".down.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(serialized)
            os.replace(temp_path, self.path)
        except Exception:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise

    def deactivate(self) -> None:
        self.path.unlink(missing_ok=True)

    def active(self) -> bool:
        return self.path.exists()

    def data(self) -> dict[str, Any]:
        try:
            raw = self.path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}
        return parsed if isinstance(parsed, dict) else {}


class MaintenanceModeBypassCookie:
    @classmethod
    def create(
        cls,
        secret: str,
        ttl: int = MAINTENANCE_BYPASS_COOKIE_TTL,
        now: int | None = None,
    ) -> str:
        current_time = int(time.time()) if now is None else now
        expires_at = current_time + ttl
        payload = {
            "expires_at": expires_at,
            "mac": cls._sign(expires_at, secret),
        }
        encoded = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        return base64.urlsafe_b64encode(encoded).decode("ascii")

    @classmethod
    def is_valid(cls, cookie: str, secret: str, now: int | None = None) -> bool:
        if not cookie or not secret:
            return False
        try:
            decoded = base64.urlsafe_b64decode(cookie.encode("ascii"))
            payload = json.loads(decoded.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return False

        if not isinstance(payload, dict):
            return False

        expires_at = payload.get("expires_at")
        mac = payload.get("mac")
        if not isinstance(expires_at, int) or isinstance(expires_at, bool) or not isinstance(mac, str):
            return False

        expected_mac = cls._sign(expires_at, secret)
        if not hmac.compare_digest(mac, expected_mac):
            return False

        current_time = int(time.time()) if now is None else now
        return expires_at >= current_time

    @classmethod
    def _sign(cls, expires_at: int, secret: str) -> str:
        return hmac.new(
            secret.encode("utf-8"),
            str(expires_at).encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()


def resolve_maintenance_mode(application: "Application[Any]") -> MaintenanceMode:
    if application.has("maintenance"):
        return cast(MaintenanceMode, application.make("maintenance"))
    return FileBasedMaintenanceMode(Path(application.storage_path("framework/down")))
