# 027. Structural config protocols for application and database settings

- Date: 2026-10-21 (amended 2026-11-08: migrations settings; the database-only settings check generalised as `ensure_config`)
- Status: Accepted

## Problem

Application config classes had to subclass a framework base to be accepted, for example `class DatabaseConfig(BaseDatabaseConfig)`. Most providers did not need this: Redis, Storage, Vite, Logging, FastAPI, AI and Broadcasting call `resolve_config`, which converts any dataclass, pydantic model or dict with `Dataclass.to_dict` and merges it over the provider defaults. Two places were nominal:

1. `DatabaseProvider.register` used a `DatabaseConfig` instance as-is but rebuilt any other dataclass as `DatabaseConfig(**fields(source))`. A plain dataclass with an extra field failed with `TypeError: DatabaseConfig.__init__() got an unexpected keyword argument`, and the user's object was replaced by a copy. `DatabaseManager` rejected anything that was not a `DatabaseConfig`, and `ShellCommand` was annotated with it.
2. `Application` bound `TConfig` to `AppConfig`, so type checkers rejected `Application(config=MyPlainConfig)` although runtime only instantiates the class and reads `debug` with `getattr`.

The first version of `DatabaseSettings` described only `default` and `connections`, but the framework also reads migrations settings: `DBMigrateCommand`, `MigrateStatusCommand`, `MigrateRollbackCommand`, `MigrateResetCommand`, `MigrateFreshCommand` and `MigrateRefreshCommand` all call `config.get("database.migrations").get("directory")`. Since v0.63.0 the provider rebuilt plain dataclasses as `DatabaseConfig(**fields)`, so a plain config without `migrations` received the base default; only `DatabaseConfig` subclasses got it through inheritance. The Protocol check in the first version of this PR rejected such configs at boot, which would have broken released applications, and `example/inertia-pingcrm-app` declared `"path"` instead of `"directory"`, so its directory resolved to `None`.

Audit of other migration-related settings: `migrations.table` is declared by `DatabaseConfig` but not read (`MigrationModel.__table__` and `Migrator` hardcode `"migrations"`). Seeder directories are `--directory`/`--seed-directory` option defaults (`databases/seeders`), not config.

## Alternatives

- **Keep the copy and drop unknown fields.** Silently loses data and still replaces the user's object.
- **Duck typing with `hasattr` only.** Works at runtime but gives type checkers nothing to check against.
- **Resolve `env()` without the `Config` metaclass**, for example with a `__post_init__` helper, so plain dataclasses gain everything the base offers. Broader change; left for a follow-up.
- **`runtime_checkable` Protocols describing the attributes the framework reads.** Chosen.

For migrations:

- **Nested `MigrationSettings` Protocol with `table`/`directory` attributes.** Every existing config, including the framework default, stores `migrations` as a `dict`, and the commands read it with `.get`; an attribute Protocol would reject all of them.
- **`TypedDict` for the keys.** A `dict[str, str]` dataclass field is not assignable to a `TypedDict` property, so plain configs would fail type checking.
- **Required `migrations` with no fallback.** Breaks plain-dataclass configs that have booted since v0.63.0 without the field.
- **Required `migrations` on the Protocol, with the provider filling the framework default when the source lacks it.** Chosen. Protocols cannot express optional members for `isinstance`, so the Protocol keeps `migrations: Mapping[str, str]` and everything typed against `DatabaseSettings` can rely on it. `DatabaseProvider` keeps the released behaviour: a source without `migrations` gets `DatabaseConfig().migrations`.

For checking a settings object against a Protocol:

- **One helper per Protocol** (the first version had a database-only helper with a hardcoded attribute tuple). Every new Protocol would need a copy, and the tuple drifts from the Protocol.
- **A method on the Protocols.** Plain dataclasses would have to implement it, which defeats structural typing.
- **A key-by-key validator per config namespace** (non-empty `default`, `default` in `connections`, migrations keys). Rejected: it duplicates the Protocols as hand-written rules and changes provider behaviour; value checks stay where the values are used.
- **One generic `ensure_config(owner, source, protocol)`.** Chosen. It keeps the database helper's semantics, takes the Protocol as an argument, lists the Protocol's members, including inherited ones, when reporting what is missing, and returns the source typed as the Protocol.

## Decision

- `fastapi_startkit.masoniteorm.config.database.DatabaseSettings` is a `runtime_checkable` Protocol with read-only `default: str`, `connections: Mapping[str, DBConfig]` and `migrations: Mapping[str, str]`. Read-only properties let dataclass fields typed `dict[str, DBConfig]` and `dict[str, str]` satisfy it.
- `fastapi_startkit.support.config.ensure_config[T](owner: str, source: object, protocol: type[T]) -> T` returns `source` when `isinstance(source, protocol)` and otherwise raises `TypeError("<owner> requires <Protocol>; missing attributes: <names>")`. Names are the Protocol's members (`__protocol_attrs__`) in declaration order, walking the MRO so members of parent Protocols come first, filtered to those `source` lacks. The Protocol must be `runtime_checkable`. basedpyright infers the return type as the Protocol. It replaces the database-only helper from the first version of this PR, which was never released, so no alias is kept. `support/config.py` becomes the `support/config/` package (`base.py` keeps `Config`, `ensure.py` holds the helper), and the package exports `Config` and `ensure_config`. It imports nothing from `masoniteorm`, so there is no import cycle and no dependency on the `database` extra.
- `DatabaseProvider.register` falls back to `DatabaseConfig()` when no source is given. When the source has no `migrations`, it is checked and passed to the manager as a `SimpleNamespace` of its `default` and `connections` plus `DatabaseConfig().migrations`; a proxy with `__getattr__` does not work because runtime Protocol checks use `inspect.getattr_static`. Otherwise the configured object is used as-is. It calls `ensure_config("DatabaseProvider", settings, DatabaseSettings)` and still raises `TypeError` for connections that are not `DBConfig`. The dotted config entry is built from the Protocol members read off the checked settings, over the `DatabaseConfig()` defaults and the source's dataclass or pydantic fields. Plain classes and `SimpleNamespace` objects therefore boot (`resolve_config` raised `'X' object is not a mapping` for them), and extra dataclass fields are kept. `DatabaseManager` calls `ensure_config("DatabaseManager", config, DatabaseSettings)`.
- `example/agents` declares `migrations`, and `example/inertia-pingcrm-app` uses `directory` instead of `path`.
- `DatabaseManager` and `ShellCommand` are typed against `DatabaseSettings`.
- `fastapi_startkit.application.AppSettings` is a `runtime_checkable` Protocol with `name`, `env`, `debug` and `timezone`, and `TConfig` is bound to it.
- `DatabaseConfig`, `AppConfig` and the other `Config` subclasses are unchanged and remain the defaults and optional bases. Subclasses keep constructor `env()` resolution and class-level default access through the `Config` metaclass, and a subclass instance is used as-is as before.

## Usage

```python
from dataclasses import dataclass, field

from fastapi_startkit.environment import env
from fastapi_startkit.masoniteorm import DBConfig, PostgresConfig


@dataclass
class DatabaseConfig:
    default: str = env("DB_CONNECTION", "postgres")
    connections: dict[str, DBConfig] = field(
        default_factory=lambda: {"postgres": PostgresConfig(host=env("DB_HOST", "localhost"))}
    )
    migrations: dict[str, str] = field(
        default_factory=lambda: {"table": "migrations", "directory": "databases/migrations"}
    )
```

```python
from fastapi_startkit.application import AppSettings
from fastapi_startkit.masoniteorm.config.database import DatabaseSettings
from fastapi_startkit.support.config import ensure_config

database = ensure_config("MyService", settings, DatabaseSettings)
app_settings = ensure_config("MyService", config, AppSettings)
```

Limitation of plain dataclasses: `env()` returns a `dataclasses.field`, so it works as a field default and as an argument to framework classes such as `PostgresConfig`, but `MyPlainConfig(default=env("X"))` stores the unresolved `Field`. Class-level default access such as `MyPlainConfig.connections` also needs the `Config` base. Subclass `Config` (or the framework base) when either is needed.

## Validation

- `tests/core/test_structural_config.py`: a plain app config and a plain database config with an extra field boot, the database settings object is the same instance, `database.migrations` is the configured mapping, a dataclass config without `migrations` fails `isinstance(..., DatabaseSettings)` but boots with the default migrations, plain-class and `SimpleNamespace` settings boot and populate the dotted entry, the framework `DatabaseConfig` and every `example/*/config/database.py` satisfy `DatabaseSettings`, a `DatabaseConfig` subclass keeps `env()` kwargs and class-level defaults, a wrong shape raises `TypeError` naming the owner, the Protocol and the missing attributes, `ensure_config` returns valid `DatabaseSettings` and `AppSettings` sources typed as the Protocol (`assert_type`) and lists every missing member for invalid ones, including members inherited from a parent Protocol, `__protocol_attrs__` exists on the Protocols in use (pinning the private CPython attribute on every supported Python), and basedpyright type-checks a copy of the file with no errors (it reports `TConfig` errors when the bound is `AppConfig`).
- `example/agents/config/database.py` drops the base class.
- Follow-ups: installer stubs still generate `class X(BaseX)`, the documentation site, re-exporting `DatabaseSettings`/`AppSettings` from package `__init__` modules, `env()` resolution for plain dataclasses, and reading `migrations.table` in `MigrationModel`/`Migrator`.

## 2026-12-12: Settings protocols for every framework config

### Problem

Only application and database settings had a Protocol. The other twelve configs the framework consumes (AI, broadcasting, cache, FastAPI, logging, mail, notifications, rate limiting, Redis, socialite services, storage, Vite) were read through `Provider.resolve_config`, which merged any dataclass, model or dict over the defaults. A config of the wrong shape (an unrelated dataclass, a plain object, a string) either crashed with `'X' object is not a mapping` or was silently ignored.

### Alternatives

- **Require the full Protocol on every source, as `DatabaseProvider` does.** Rejected: released applications and the framework's own tests pass partial dataclasses and dicts that rely on the provider filling the rest from the default config; requiring every member would break them.
- **Check the merged result against the Protocol.** Rejected: the merge always starts from the complete default config, so the check can never fail.
- **One shared base Protocol.** Rejected: the configs share no members beyond what each Protocol already lists.
- **A Protocol per config, colocated with the config, checked by `resolve_config` as a shape guard.** Chosen.

### Decision

- Each config module defines a `runtime_checkable` read-only Protocol next to its dataclass: `AISettings`, `BroadcastingSettings`, `CacheSettings`, `FastAPISettings`, `LoggingSettings`, `MailSettings`, `NotificationSettings`, `RateLimiterSettings`, `RedisSettings`, `ServicesSettings`, `StorageSettings` and `ViteSettings`. With `AppSettings` and `DatabaseSettings` every framework config has one. The existing `*Config` dataclasses satisfy them unchanged, so `env()` and `Config` behaviour is untouched.
- `Provider.resolve_config(default, settings=None)` takes the Protocol. When a source is configured it must be a dataclass, model or dict that provides at least one of the Protocol's members (read with `protocol_members`); anything else raises `TypeError("<Provider> requires <Protocol>; ...")` listing the members. Missing members still come from the default config. All framework providers pass their Protocol. Third-party providers that omit the argument are unchanged.
- `DatabaseProvider` and `DatabaseManager` keep the stricter `ensure_config` check because they use the object as-is rather than merging it.

### Validation

`tests/core/test_config_protocols.py`: every framework config instance satisfies its Protocol, `ensure_config` rejects an empty object for each Protocol and names its members, `resolve_config` merges a full plain dataclass, accepts partial dataclasses and dicts, and rejects an unrelated dataclass, an unrelated dict, an attribute-only namespace and a string.

## 2026-12-12: `env().value()`, `Config.resolve` and `Depends(ConfigClass)`

Problem: reading a resolved `env()` value outside a dataclass needed the separate `value(env(...))` helper, and route handlers had no typed way to receive the application's config object (`Config.get("database")` is untyped; `app.make(DatabaseConfig)` autowires a fresh instance).

Decision:

- `env()` returns an `EnvField` (a `Field` subclass without extra state, applied by `__class__` swap because `Field.__init__` parameters differ across Python versions) whose `value()` runs the same read and cast as the dataclass default factory. Dataclass use is unchanged. The overloads still type the result as the value, so type checkers do not see `.value()`; `value(env(...))` remains the typed spelling.
- `Config.resolve(config_class: type[T]) -> T` calls `app().make(config_class)` and is framework-agnostic (queue workers, commands). `fastapi_startkit.Depends(config_class)` (also re-exported from `fastapi_startkit.fastapi`) wraps FastAPI's `Depends` with a resolver delegating to `Config.resolve`, imports FastAPI lazily, and is typed as the class: `config: DatabaseConfig = Depends(DatabaseConfig)`.
- `DatabaseProvider.register` binds the configured source instance under `DatabaseConfig` and, for dataclass sources, under its own class, so the resolver returns the original object. Other providers can bind their config class the same way; an unbound class is autowired as before.
- No new config protocol: `DatabaseSettings` and `ensure_config` already cover the required structure.

Validation: `tests/core/test_config_depends.py` covers `env().value()` casting, `env()` as a dataclass default, and `Depends` returning the identical configured instance through FastAPI for `DatabaseConfig` and a plain dataclass.

## 2026-12-12: `Provider.validate_config` and `Depends` usable anywhere

### Problem

Package authors had to combine `resolve_config`, `merge_config_from` and manual container binds to register a validated config, and `Depends(ConfigClass)` only worked as a FastAPI parameter default, so providers, commands and queue workers could not read the same config through it.

### Alternatives

- **Extend `resolve_config` to bind.** Rejected: it is lenient by design (partial sources merge over defaults); a package that requires a complete config needs the strict `ensure_config` check.
- **Make `Depends` return the instance only when no request is active.** Rejected: route defaults are evaluated at import time, outside any request, so the marker would be lost.
- **A marker that forwards attribute access to the registered config, resolved lazily.** Chosen.

### Decision

- `Provider.validate_config(protocol) -> T` runs `ensure_config` on the config the application passed (a missing config fails like a non-conforming one), merges its values into the config tree under `provider_key`, and binds the object in the container under the Protocol and under its own class when that differs. `resolve_config` stays for lenient providers.
- `fastapi_startkit.Depends(cls)` returns a `fastapi.params.Depends` subclass whose dependency resolves `Config.resolve(cls)` and whose attribute access forwards to the same instance, so `Depends(Settings).timeout` works in providers, commands and workers while `x: Settings = Depends(Settings)` still injects the instance in routes. Without FastAPI installed it returns the resolved instance directly.

### Validation

`tests/core/test_validate_config.py`: binding under Protocol and class, tree merge, `TypeError` for partial and missing config, attribute reads outside routes, injection of the identical instance through FastAPI, and the no-FastAPI fallback.

## 2026-12-12: `Provider.config()` lifecycle hook, `Provider._config`, two-arg `validate_config` and unregistered `Config.resolve`

### Problem

1. `Provider.__init__` stored the passed config on `self.config`, shadowing any `def config(self)` method on a subclass, and `Application.register_providers` never invoked `provider.config()` before `provider.register()`.
2. `Provider.validate_config(protocol)` only accepted one argument, while package docs pass `self.validate_config(Settings, self._config)`.
3. `Config.resolve(cls)` delegated to `Container.make(cls)` even when `cls` was unbound; `Container.resolve(cls)` then tried to DI-resolve `bool`, `float` and generic annotations (such as `DatabaseConfig.connections: dict[str, DBConfig]`), corrupting default values instead of instantiating the config class with its `env()` defaults.

### Alternatives

- **Run a separate `config()` pass across all providers before any `register()`.** Rejected: `ConfigurationProvider` is a default provider whose `register()` binds `"config"`; running user `config()` hooks before `ConfigurationProvider.register()` would fail inside `merge_config_from`.
- **Keep `self.config` as an attribute and avoid a `config()` hook.** Rejected: separating config validation into `Provider.config()` keeps `register()` focused on service bindings and matches the package development documentation.

### Decision

- `Provider.__init__` stores the raw passed config on `self._config` and exposes a `config(self) -> Any` hook (default no-op). `Application.register_providers` calls `provider.config()` when it is callable, immediately before `provider.register()`, so external providers that still assign a data object to `self.config` continue to boot.
- `Provider.validate_config(protocol, config=_UNSET)` accepts an optional explicit config source (defaulting to `self._config`), supporting both `validate_config(Settings)` and `validate_config(Settings, self._config)`.
- `Config.resolve(config_class)` returns the container binding when `config_class` is bound (or swapped, or matched by `container.has` for non-Protocol classes) and otherwise instantiates `config_class()` directly so `env()` and dataclass defaults run cleanly.
- `Application.add_middleware` accepts any ASGI middleware type (`type[Any]`) and `Provider.publishes` accepts `Mapping[str | Path, str]`.

### Validation

`tests/core/test_package_development.py`: `config()` runs before `register()` and `boot()`, `validate_config` accepts one or two arguments and rejects explicit `None`, unregistered `DatabaseConfig` and custom `env()` dataclasses resolve with their defaults, unregistered Protocols raise `TypeError`, and every package-development example (provider, `Depends`, routes, ASGI middleware, static assets, exception rendering, `provider:publish`, console command and `InstallCommand`) runs end to end.

## 2026-12-17: Standardize on `<Name>ConfigProtocol` + `stubs/config.py.stub` and eliminate duplicate top-level `*Config` classes

### Problem

1. Framework config modules defined two classes for every namespace — a concrete `*Config(Config)` class alongside a `*Settings(Protocol)` — duplicating every field and encouraging apps to subclass framework `*Config` classes instead of owning plain dataclasses.
2. Eleven providers published their internal `config/*.py` module directly to `config/<name>.py`, leaking `Protocol` definitions into application config files; `AIProvider` and `ReverbProvider` did not publish config files at all.
3. Only providers calling `validate_config` bound their config Protocol in the container. Lenient providers calling `resolve_config`, `DatabaseProvider`, and `Application.configure_config` left `Depends(<Name>ConfigProtocol)` and `Config.resolve(<Name>ConfigProtocol)` raising `TypeError: Protocols cannot be instantiated`.
4. `ViteProvider` still reconstructed `ViteConfig(**config)` in `register()` and `boot()`, rejecting plain user dataclasses with extra fields.
5. `Provider.__init__` was annotated with `Application[AppConfig]` instead of `Application[AppConfigProtocol]`, 13 Protocols were not exported from package roots, and 8 Protocols referenced concrete `Config`/`RedisConnectionConfig` or bare `object` types.

### Alternatives

- **Keep both concrete `*Config` classes and `*Settings` Protocols in framework modules.** Rejected: duplicates every config surface, contradicts the package-development guide's stub-publishing pattern, and leaks Protocols when providers publish their internal config files.
- **Switch all lenient framework providers from `resolve_config` to `validate_config`.** Rejected: partial dataclasses and dicts are still supported by lenient providers and must keep merging over provider defaults.
- **Keep `resolve_config` unbound and bind manually in each provider.** Rejected: duplicates binding logic across every provider.
- **Single `<Name>ConfigProtocol` per framework module + internal `default_<name>_config()` factory + clean `stubs/config.py.stub` published by every provider, with automatic container binding in `resolve_config`, `DatabaseProvider`, and `Application`.** Chosen.

### Decision

- Rename all config Protocols to `<Name>ConfigProtocol`: `AppConfigProtocol`, `AIConfigProtocol`, `BroadcastingConfigProtocol`, `CacheConfigProtocol`, `DatabaseConfigProtocol`, `FastAPIConfigProtocol`, `LoggingConfigProtocol`, `MailConfigProtocol`, `NotificationConfigProtocol`, `RateLimiterConfigProtocol`, `RedisConfigProtocol`, `RedisOptionsConfigProtocol`, `RedisConnectionConfigProtocol`, `ServicesConfigProtocol`, `OAuthProviderConfigProtocol`, `StorageConfigProtocol`, and `ViteConfigProtocol`. Export each from its package root (and `config/__init__.py` where present) in `__all__`.
- Remove all 14 duplicate top-level concrete `*Config` classes (`AppConfig`, `AIConfig`, `BroadcastingConfig`, `CacheConfig`, `DatabaseConfig`, `FastAPIConfig`, `LoggingConfig`, `MailConfig`, `NotificationConfig`, `RateLimiterConfig`, `RedisConfig`, `ServicesConfig`, `StorageConfig`, `ViteConfig`) from framework config modules. Nested driver/store helper configs (`SQLiteConfig`, `PostgresConfig`, `ArrayStoreConfig`, `SmtpMailerConfig`, etc.) remain for stubs and applications.
- Keep bare provider registration (`Application(providers=[CacheProvider])`) working via internal `default_<name>_config() -> SimpleNamespace` factories in each config module (`Provider.resolve_config` converts `SimpleNamespace` defaults to dicts for merging while keeping `Dataclass.to_dict` strict for user configs).
- Add `stubs/config.py.stub` to all 13 configurable packages containing a plain `@dataclass class <Name>Config` (with `env(...)` defaults, not inheriting `Config`) and update all 13 providers (including `AIProvider` and `ReverbProvider`) to publish their `stubs/config.py.stub` to `config/<name>.py`. Update installer stubs (`installer/stubs/`) to generate plain dataclasses without inheriting framework base classes.
- `Provider.resolve_config(default, settings=None)` retains its `dict[str, Any]` return value and binds a `settings`-compliant object under `settings` (and under its concrete class when non-dict and non-`SimpleNamespace`). `DatabaseProvider.register` binds `DatabaseConfigProtocol` (and the concrete dataclass when provided). `Application.configure_config` validates via `ensure_config("Application", instance, AppConfigProtocol)` and binds `AppConfigProtocol` (and `type(instance)` when non-`SimpleNamespace`).
- `ViteProvider` drops `ViteConfig(**config)` reconstruction and consumes `self.app.make(ViteConfigProtocol)` structurally.
- `Provider.__init__` is annotated with `Application[AppConfigProtocol]`.
- `AIConfigProtocol.providers`, `BroadcastingConfigProtocol.connections`, `CacheConfigProtocol.stores`, `LoggingConfigProtocol.channels`, `MailConfigProtocol.mailers`, and `StorageConfigProtocol.disks` use `Mapping[str, object]`; `RedisConfigProtocol` uses `RedisOptionsConfigProtocol` and `Mapping[str, RedisConnectionConfigProtocol]`; `ServicesConfigProtocol.google` uses `OAuthProviderConfigProtocol`.

### Validation

`tests/core/test_config_protocol_compliance.py` (`unittest` style): verifies `Depends(<Name>ConfigProtocol)` and `Config.resolve(<Name>ConfigProtocol)` for all 14 Protocols (default and custom plain dataclasses with extra fields), package-root exports and removal of duplicate concrete `*Config` exports, `provider:publish` for all 13 configurable providers (verifying published `config/<name>.py` files contain no `Protocol` and instantiate objects satisfying their `<Name>ConfigProtocol`), `ViteProvider` extra-field tolerance, `Application` `AppConfigProtocol` validation/binding, and structural compatibility of decoupled nested Protocols.
