<p align="center">
    <img src="https://raw.githubusercontent.com/fastapi-startkit/fastapi-startkit-framework/main/art/logo-light.svg" alt="FastAPI Startkit" width="336">
</p>

<p align="center">
    <a href="https://github.com/fastapi-startkit/fastapi-startkit-framework/actions/workflows/test.yml"><img src="https://github.com/fastapi-startkit/fastapi-startkit-framework/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
    <a href="https://pypi.org/project/fastapi-startkit/"><img src="https://img.shields.io/pypi/dm/fastapi-startkit.svg" alt="Monthly Downloads"></a>
    <a href="https://pypi.org/project/fastapi-startkit/"><img src="https://img.shields.io/pypi/v/fastapi-startkit.svg" alt="Latest Stable Version"></a>
    <a href="https://github.com/fastapi-startkit/fastapi-startkit-framework/blob/main/LICENSE"><img src="https://img.shields.io/pypi/l/fastapi-startkit.svg" alt="License"></a>
</p>

## Introduction

FastAPI Startkit is a modular, provider-driven framework for building async Python web applications with FastAPI. It brings an IoC service container, dataclass configuration, an async-first ORM, facades, a Cleo-powered `artisan` console, and Vite/Inertia frontend integration together into a single cohesive foundation.

## Official Documentation

Documentation for FastAPI Startkit can be found on the [FastAPI Startkit website](https://fastapi-startkit.github.io).

## Installation

Create a new application with the installer (requires [uv](https://docs.astral.sh/uv/)):

```bash
uvx fastapi-startkit init my-app
```

The installer asks which services, database, and frontend to set up, generates the project, and runs `uv sync`. Then start the server:

```bash
cd my-app
uv run python artisan serve
```

Pass `.` to create the application in the current empty directory, or skip the prompts with options:

```bash
uvx fastapi-startkit init . --no-interaction
uvx fastapi-startkit init my-app --app=web --frontend=react
```

| Option | Values |
| --- | --- |
| `--app` | `web` (default), `worker`, or `both` |
| `--database` | `none`, `sqlite` (default), `postgres`, or `mysql` |
| `--frontend` | `none` (default), `react`, or `vue` |
| `--dry-run` | Show the plan without creating files |
| `--no-deps` | Generate files without installing Python dependencies |
| `-n`, `--no-interaction` | Use the defaults and option values without prompting |

Run `uvx fastapi-startkit init --help` for the full reference.

### Adding to an Existing Project

```bash
uv add fastapi-startkit
```

Optional extras enable additional capabilities:

```bash
fastapi-startkit[fastapi]    # FastAPI + Starlette
fastapi-startkit[database]   # SQLAlchemy async ORM
fastapi-startkit[vite]       # Jinja2 for Vite integration
fastapi-startkit[ai]         # LangChain agents
```

### Python Versions

Python 3.12, 3.13, 3.14, and 3.15 are supported.

> [!NOTE]
> The `ai` extra cannot be installed on Python 3.15 or newer yet. It depends on `langgraph`, which requires `ormsgpack`, and `ormsgpack` does not support Python 3.15 yet. Use Python 3.14 or older for the `ai` extra. Every other extra works on 3.15.

## Contributing

Thank you for considering contributing to FastAPI Startkit! Please open an issue or submit a pull request on [GitHub](https://github.com/fastapi-startkit/fastapi-startkit-framework).

## Code of Conduct

In order to ensure that the FastAPI Startkit community is welcoming to all, please treat fellow contributors with respect and maintain constructive, inclusive discussions across issues, pull requests, and community channels.

## Security Vulnerabilities

If you discover a security vulnerability within FastAPI Startkit, please report it privately via [GitHub Security Advisories](https://github.com/fastapi-startkit/fastapi-startkit-framework/security/advisories/new) or by emailing `tmgbedu@gmail.com` rather than opening a public issue. All security vulnerabilities will be promptly addressed.

## License

FastAPI Startkit is open-sourced software licensed under the [MIT license](https://github.com/fastapi-startkit/fastapi-startkit-framework/blob/main/LICENSE).
