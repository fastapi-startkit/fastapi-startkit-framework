# 092. Bind an existing FastAPI instance to `Application`

Date: 2026-12-15

## Problem

Apps that already own a `FastAPI()` (routes, middleware) could not hand it to `Application`. `FastAPIProvider.register()` always created a new instance, and `Application.__init__` had no `fastapi` argument. Calling `use_fastapi()` after construction came too late: providers had already booted against a lazily created instance.

## Alternatives

1. Only a `fastapi=` constructor argument. Does not cover the fluent `.use_fastapi()` form.
2. Make `use_fastapi()` a plain setter. Anything providers attached during boot is lost.
3. Constructor argument, plus `use_fastapi()` that copies what the previous instance holds. Rejected: providers such as Telescope bind routes to the instance they saw at boot, and copying cannot rebind them reliably.
4. Constructor argument and deprecating `use_fastapi()`.

## Decision

Option 4.

- `Application(fastapi=...)` binds the instance before providers register, so providers attach routes, middleware and exception handlers to it. `application.fastapi` returns that same object.
- `FastAPIProvider.register()` reuses the bound instance instead of creating a new one.
- `use_fastapi(fastapi)` is deprecated (`DeprecationWarning`, removal in 1.0). Application construction boots providers, so a later swap loses the routes and middleware they attached to the earlier instance. It still sets the instance and returns `self`. `FastAPIProvider` assigns the instance it creates directly, so it does not trigger the warning; no new public method is added.
- Lazily creating a bare `FastAPI()` on first `application.fastapi` access when nothing was passed or registered is deprecated (`DeprecationWarning`, removal in 1.0). Raising immediately was rejected as breaking for apps relying on the implicit instance.
- `fastapi` is only imported under `TYPE_CHECKING`, so the package works without the `[fastapi]` extra.
- `Application[AppConfig](providers=[...])` and `(Provider, Config)` tuples already work and are unchanged; `DatabaseProvider` was already exported from `fastapi_startkit.masoniteorm`.

## Validation

Unit tests cover the constructor argument, `Application[AppConfig]`, `providers=`, route preservation, `FastAPIProvider` attaching to the passed instance, the `use_fastapi()` deprecation, and the unchanged `Application(base_path)` default.
