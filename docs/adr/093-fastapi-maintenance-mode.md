# 093. Maintenance mode for the FastAPI module

Date: 2026-12-19

## Problem

Applications built on `fastapi_startkit.fastapi` have no built-in way to put an HTTP service into maintenance mode during deployments or migrations while still allowing operators to verify the live application through a secret bypass URL (`artisan down --secret="..."` / `artisan up`).

## Alternatives

1. **In-memory flag on `Application` or `FastAPIProvider`.** Rejected: CLI commands (`artisan down`, `artisan up`) run in a separate process from the ASGI server, so state must be persisted across processes.
2. **Database or cache-only driver.** Rejected as the default: adds an external dependency (SQLAlchemy or CacheProvider) to apps that only install the `fastapi` extra. A `MaintenanceMode` protocol still allows swapping in a cache- or database-backed driver later via the container.
3. **Require `APP_KEY` or `itsdangerous` for bypass cookie signing.** Rejected: `AppConfig` does not require an `APP_KEY`, and signing the cookie payload directly with the maintenance secret via HMAC-SHA256 (mirroring Laravel's `MaintenanceModeBypassCookie`) requires no extra configuration or dependencies and automatically invalidates cookies from previous maintenance windows when a new secret is used.
4. **Starlette `BaseHTTPMiddleware` for maintenance interception.** Rejected: `BaseHTTPMiddleware` buffers streaming responses and has `ContextVar` caveats. Pure ASGI middleware (`PreventRequestsDuringMaintenance`) avoids those issues and matches `ViteMiddleware`.
5. **Register maintenance middleware outside `RequestLifecycleMiddleware`.** Rejected: placing `PreventRequestsDuringMaintenance` inside `RequestLifecycleMiddleware` ensures `RequestHandled` events and `X-Request-Id` headers are still emitted for 503/302 maintenance responses while still short-circuiting before application routes.

## Decision

Add Laravel-style maintenance mode to `fastapi_startkit.fastapi`:

- **Storage and contract (`fastapi/maintenance.py`):**
  - `MaintenanceMode` runtime-checkable protocol with `activate(payload)`, `deactivate()`, `active()`, and `data()`.
  - `FileBasedMaintenanceMode` persists the JSON payload atomically (temp file + `os.replace`) at `storage/framework/down` (resolved via `app.storage_path("framework/down")`). `deactivate()` unlinks the file (`missing_ok=True`).
  - `FastAPIProvider.register()` binds `"maintenance"` to `FileBasedMaintenanceMode` if `"maintenance"` is not already bound in the container, allowing applications or tests to swap in custom drivers.
- **Bypass cookie (`MaintenanceModeBypassCookie`):**
  - Cookie name: `fastapi_startkit_maintenance`, TTL: 12 hours (43,200 seconds).
  - Payload: URL-safe base64-encoded JSON `{"expires_at": <unix_int>, "mac": <hmac_sha256_hex>}` where `mac` is `HMAC-SHA256(secret, str(expires_at))`.
  - Verification decodes and validates types, checks the HMAC with `hmac.compare_digest`, and ensures `expires_at >= int(time.time())`.
  - Set with `httponly=True`, `samesite="lax"`, `path="/"`, `max_age=43200`, and `secure=(request.url.scheme == "https")`.
- **Middleware (`PreventRequestsDuringMaintenance` in `fastapi/middleware.py`):**
  - Pure ASGI middleware registered by `FastAPIProvider.boot()` inside `RequestLifecycleMiddleware` (with the app's bound `maintenance` instance).
  - Non-HTTP scopes and inactive maintenance mode pass straight through.
  - When active:
    1. Requests matching `except_paths` (glob patterns) pass through.
    2. If `secret` is configured and `request.url.path.strip("/")` matches `secret.strip("/")` (constant-time comparison), responds with `302` to `/` and sets the signed bypass cookie.
    3. If `secret` is configured and the request carries a valid `fastapi_startkit_maintenance` cookie, the request proceeds normally.
    4. If `redirect` is configured and the request path differs from the normalized target path, responds with `302` to the target path.
    5. Otherwise returns the maintenance response (`HTMLResponse` when `template` is set via `--render`, `JSONResponse({"message": "Service Unavailable"})` otherwise) using the configured `status` (default `503`) and optional `Retry-After` (`retry`) and `Refresh` (`refresh`) headers.
- **CLI commands (`fastapi/commands/down_command.py`, `fastapi/commands/up_command.py`):**
  - Registered by `FastAPIProvider.boot()` alongside `ServeCommand`.
  - `down` supports `--secret`, `--with-secret` (generates a UUID4 secret and prints it), `--status` (default `503`), `--retry`, `--refresh`, `--redirect`, and `--render` (reads an HTML file into the payload's `template`). Reports when already down and validates integer/file arguments.
  - `up` deactivates maintenance mode and reports when the application is already live.
- **Public exports:** `MaintenanceMode`, `FileBasedMaintenanceMode`, `MaintenanceModeBypassCookie`, `PreventRequestsDuringMaintenance`, `DownCommand`, and `UpCommand` are exported from `fastapi_startkit.fastapi` (and the commands from `fastapi_startkit.fastapi.commands`).

## Validation

`unittest`-style unit and integration tests under `fastapi_startkit/tests/fastapi/` cover:
- `FileBasedMaintenanceMode` activation, atomic write, payload reading, deactivation, and missing/corrupt file handling.
- `MaintenanceModeBypassCookie` creation, valid verification, wrong secret, tampered MAC/payload, malformed base64/JSON, and expired timestamps.
- `DownCommand` and `UpCommand` via Cleo `CommandTester` (all options, `--with-secret`, already down/up messages, invalid `--status`/`--retry`/`--refresh`/`--render`).
- End-to-end FastAPI HTTP behavior via `TestClient`: 503 response, custom status, `Retry-After` and `Refresh` headers, `--redirect` (including loop prevention), `--render` HTML, `/{secret}` redirect + cookie issuance, bypassed subsequent requests, rejection of missing/invalid/tampered/expired cookies, `except_paths`, and normal responses after `artisan up`.
- Full test suite (`uv run pytest --ignore=tests/masoniteorm/postgres --cov --cov-report=term-missing`) passing with >= 80% coverage, plus `uv run pyrefly check` and `uv run ruff check`.
