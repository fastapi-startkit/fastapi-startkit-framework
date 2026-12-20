"""ASGI middleware that emits a structured ``RequestHandled`` event per request.

This is dispatch-only: it fires the event through the framework's existing
Event dispatcher (task #940) and does not persist, log, or render anything
itself. Consumers — a logging listener, tests, future tooling — register
listeners the normal way via ``Event.listen(RequestHandled, ...)``.

Out of scope for this middleware (left as extension points for follow-up
work): DB query watchers, exception watchers, and any other Telescope-style
watcher, plus storage/UI for the emitted events.
"""

import fnmatch
import hmac
import time
import uuid
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, cast
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from fastapi_startkit.container import Container
from fastapi_startkit.events.helpers import event

from .events import RequestHandled
from .maintenance import (
    MAINTENANCE_BYPASS_COOKIE_NAME,
    MAINTENANCE_BYPASS_COOKIE_TTL,
    MaintenanceMode,
    MaintenanceModeBypassCookie,
    resolve_maintenance_mode,
)

if TYPE_CHECKING:
    from starlette.types import ASGIApp, Receive, Scope, Send

    from fastapi_startkit.application import Application

REQUEST_ID_HEADER = "X-Request-Id"


class RequestLifecycleMiddleware(BaseHTTPMiddleware):
    """Dispatches ``RequestHandled`` (method, path, status, duration, request id)."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = request.headers.get(REQUEST_ID_HEADER) or str(uuid.uuid4())
        request.state.request_id = request_id

        started_at = time.perf_counter()
        response = None
        try:
            response = await call_next(request)
            return response
        finally:
            duration_ms = (time.perf_counter() - started_at) * 1000
            status_code = response.status_code if response is not None else 500

            if response is not None:
                response.headers.setdefault(REQUEST_ID_HEADER, request_id)

            await event(
                RequestHandled(
                    method=request.method,
                    path=request.url.path,
                    status_code=status_code,
                    duration_ms=duration_ms,
                    request_id=request_id,
                )
            )


class PreventRequestsDuringMaintenance:
    def __init__(
        self,
        app: "ASGIApp",
        maintenance: MaintenanceMode | None = None,
        except_paths: Sequence[str] = (),
    ) -> None:
        self.app = app
        self.maintenance = maintenance
        self.except_paths = tuple(except_paths)

    async def __call__(self, scope: "Scope", receive: "Receive", send: "Send") -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        maintenance = self._resolve_maintenance()
        if not maintenance.active():
            await self.app(scope, receive, send)
            return

        data = maintenance.data()
        if not data:
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        if self._in_except_paths(request.url.path):
            await self.app(scope, receive, send)
            return

        secret = data.get("secret")
        if isinstance(secret, str) and secret:
            if self._matches_secret_path(request.url.path, secret):
                response = self._bypass_redirect_response(request, secret)
                await response(scope, receive, send)
                return

            if self._has_valid_bypass_cookie(request, secret):
                await self.app(scope, receive, send)
                return

        redirect = data.get("redirect")
        if isinstance(redirect, str) and redirect:
            target = self._normalize_redirect(redirect)
            if self._should_redirect(request.url.path, target):
                response = RedirectResponse(url=target, status_code=302)
                await response(scope, receive, send)
                return

        response = self._maintenance_response(data)
        await response(scope, receive, send)

    def _resolve_maintenance(self) -> MaintenanceMode:
        if self.maintenance is not None:
            return self.maintenance
        application = cast("Application[Any]", Container.instance())
        return resolve_maintenance_mode(application)

    def _in_except_paths(self, path: str) -> bool:
        stripped = path.lstrip("/")
        for pattern in self.except_paths:
            normalized = pattern.lstrip("/")
            if fnmatch.fnmatchcase(stripped, normalized) or fnmatch.fnmatchcase(path, pattern):
                return True
        return False

    def _matches_secret_path(self, path: str, secret: str) -> bool:
        normalized_secret = secret.strip("/")
        if not normalized_secret:
            return False
        return hmac.compare_digest(path.strip("/"), normalized_secret)

    def _has_valid_bypass_cookie(self, request: Request, secret: str) -> bool:
        cookie = request.cookies.get(MAINTENANCE_BYPASS_COOKIE_NAME)
        if not cookie:
            return False
        return MaintenanceModeBypassCookie.is_valid(cookie, secret)

    def _bypass_redirect_response(self, request: Request, secret: str) -> RedirectResponse:
        response = RedirectResponse(url="/", status_code=302)
        response.set_cookie(
            key=MAINTENANCE_BYPASS_COOKIE_NAME,
            value=MaintenanceModeBypassCookie.create(secret),
            max_age=MAINTENANCE_BYPASS_COOKIE_TTL,
            path="/",
            httponly=True,
            samesite="lax",
            secure=request.url.scheme == "https",
        )
        return response

    def _normalize_redirect(self, redirect: str) -> str:
        if redirect.startswith(("http://", "https://")):
            return redirect
        return "/" + redirect.lstrip("/")

    def _should_redirect(self, path: str, target: str) -> bool:
        if target.startswith(("http://", "https://")):
            return True
        return path != (urlsplit(target).path or "/")

    def _build_headers(self, data: dict[str, Any]) -> dict[str, str]:
        headers: dict[str, str] = {}
        retry = data.get("retry")
        if retry is not None:
            headers["Retry-After"] = str(retry)
        refresh = data.get("refresh")
        if refresh is not None:
            headers["Refresh"] = str(refresh)
        return headers

    def _maintenance_response(self, data: dict[str, Any]) -> Response:
        status_code = int(data.get("status", 503))
        headers = self._build_headers(data)
        template = data.get("template")
        if isinstance(template, str):
            return HTMLResponse(content=template, status_code=status_code, headers=headers)
        return JSONResponse(
            content={"message": "Service Unavailable"},
            status_code=status_code,
            headers=headers,
        )
