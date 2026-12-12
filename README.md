<p align="center">
    <picture>
        <source media="(prefers-color-scheme: dark)" srcset="art/logo-dark.svg">
        <source media="(prefers-color-scheme: light)" srcset="art/logo-light.svg">
        <img src="art/logo-light.svg" alt="FastAPI Startkit" width="336">
    </picture>
</p>

<p align="center">
    <a href="https://github.com/fastapi-startkit/fastapi-startkit-framework/actions/workflows/test.yml"><img src="https://github.com/fastapi-startkit/fastapi-startkit-framework/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
    <a href="https://pypi.org/project/fastapi-startkit/"><img src="https://img.shields.io/pypi/dm/fastapi-startkit.svg" alt="Monthly Downloads"></a>
    <a href="https://pypi.org/project/fastapi-startkit/"><img src="https://img.shields.io/pypi/v/fastapi-startkit.svg" alt="Latest Stable Version"></a>
    <a href="LICENSE"><img src="https://img.shields.io/pypi/l/fastapi-startkit.svg" alt="License"></a>
</p>

## Introduction

FastAPI Startkit is a modular, provider-driven framework for building async Python web applications with FastAPI. It brings an IoC service container, dataclass configuration, an async-first ORM, facades, a Cleo-powered `artisan` console, and Vite/Inertia frontend integration together into a single cohesive foundation.

## Official Documentation

Documentation for FastAPI Startkit can be found on the [FastAPI Startkit website](https://fastapi-startkit.github.io).

## Getting Started

Create a new application using the installer (requires [uv](https://docs.astral.sh/uv/)):

```bash
uvx fastapi-startkit init my-app
cd my-app
uv run python artisan serve
```

Or add the package to an existing project:

```bash
uv add fastapi-startkit
```

### Python Versions

Python 3.12, 3.13, 3.14, and 3.15 are supported. The `fastapi-startkit[ai]` extra cannot be installed on Python 3.15 or newer yet because its `langgraph` dependency requires `ormsgpack`, which does not yet support 3.15. Use Python 3.14 or older for the `ai` extra.

### Repository Structure

| Directory | Description |
| --- | --- |
| `fastapi_startkit/` | Core framework package published as [`fastapi-startkit`](https://pypi.org/project/fastapi-startkit/) on PyPI |
| `example/` | Standalone example applications demonstrating framework features |
| `docs/` | Architecture Decision Records (ADRs) |

## Contributing

Thank you for considering contributing to FastAPI Startkit! Please open an issue or submit a pull request on GitHub.

After cloning the repository, activate the git hooks so the pre-commit hook runs `ruff check --fix` on the core package before every commit:

```bash
git config core.hooksPath .githooks
```

## Code of Conduct

In order to ensure that the FastAPI Startkit community is welcoming to all, please treat fellow contributors with respect and maintain constructive, inclusive discussions across issues, pull requests, and community channels.

## Security Vulnerabilities

If you discover a security vulnerability within FastAPI Startkit, please report it privately via [GitHub Security Advisories](https://github.com/fastapi-startkit/fastapi-startkit-framework/security/advisories/new) or by emailing `tmgbedu@gmail.com` rather than opening a public issue. All security vulnerabilities will be promptly addressed.

## License

FastAPI Startkit is open-sourced software licensed under the [MIT license](LICENSE).
