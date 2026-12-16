# 092. Default APP_ENV to development

Date: 2026-12-15

## Status

Accepted.

## Problem

`Environment.resolve_environment()` raised `ValueError: Unable to determine environment.` when no `.env` existed and `APP_ENV` was unset, and `APP_ENV not set after loading .env` when `.env` lacked the key. A minimal app run with `fastapi dev main.py` failed before doing anything.

## Alternatives

- Keep raising and document that `APP_ENV` is required: hostile to minimal apps.
- Default only when `.env` is missing: leaves the second error for a `.env` without `APP_ENV`.
- Default to `production`: unsafe, enables non-debug behaviour implicitly.

## Decision

When nothing determines the environment, resolve to `development`. Precedence is unchanged: pytest (`testing`), explicit `env` argument, `--env` flag, process `APP_ENV`, `.env`'s `APP_ENV`, then the `development` default. Resolution only decides the name: it reads `--env` (stripping it from `sys.argv`), process `APP_ENV` and the `APP_ENV` value in `.env` without applying any file or touching `os.environ`. `Application.load_environment()` pins the resolved value, so `APP_ENV` is then `development` for config.

## Validation

`ResolveEnvironmentTest` in `tests/environment/test_env.py` covers the default (with and without `.env`) and every precedence level.
