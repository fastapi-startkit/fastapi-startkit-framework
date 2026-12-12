# 092. `env().value()` and `Depends(ConfigClass)`

- Date: 2026-12-12
- Status: Accepted

## Problem

1. `env()` returns a `dataclasses.Field`, so reading a resolved value outside a dataclass needed the separate `value(env(...))` helper.
2. Route handlers had no typed way to receive the application's config object. `Config.get("database")` is untyped and `app.make(DatabaseConfig)` autowires a fresh instance instead of the one the application was configured with.
3. The config protocol requested by the task already exists: `DatabaseSettings` and `ensure_config` (ADR 027) validate the required `default`/`connections` structure, and `DatabaseConfig` conforms.

## Alternatives

- **A new `ConfigProtocol` base.** Duplicates ADR 027; rejected.
- **Resolve configs through the dotted `config` tree in `Depends`.** The tree stores dicts, not the original object; rejected.
- **A `Field` subclass built with its constructor.** `Field.__init__` gained parameters across Python versions; rejected for the `__class__` swap on a slot-compatible subclass.

## Decision

- `env()` returns an `EnvField` (a `Field` subclass without extra state) whose `value()` runs the same read and cast as the dataclass default factory. Dataclass use is unchanged. The overloads still type the result as the value for field defaults, so type checkers do not see `.value()`; `value(env(...))` remains the typed spelling.
- `Config.resolve(config_class: type[T]) -> T` (framework-agnostic, for queue workers and commands) calls `app().make(config_class)`. `fastapi_startkit.Depends(config_class: type[T]) -> T` wraps FastAPI's `Depends` with a resolver that delegates to `Config.resolve`; it imports FastAPI lazily so the name is importable without the extra (also re-exported from `fastapi_startkit.fastapi`); it is typed as the class so handlers annotate `config: DatabaseConfig = Depends(DatabaseConfig)`.
- `DatabaseProvider.register` binds the configured source instance in the container under `DatabaseConfig` and, for dataclass sources, under its own class, so the resolver returns the original object. Other providers can bind their config class the same way; an unbound class is autowired as before.

## Validation

`tests/core/test_config_depends.py`: `env().value()` casts to the default's type, `env()` still works as a dataclass default, and `Depends` returns the identical configured instance through FastAPI for both `DatabaseConfig` and a plain dataclass.
