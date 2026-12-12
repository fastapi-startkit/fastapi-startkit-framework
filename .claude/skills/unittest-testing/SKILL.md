---
name: unittest-testing
description: Write and modify all Python tests in unittest style (unittest.TestCase / unittest.IsolatedAsyncioTestCase, setUp/tearDown/asyncSetUp, self.assert* methods, subTest, unittest.mock) instead of bare pytest functions or fixtures. Use whenever creating, editing, or reviewing tests in this repository.
---

# Writing Tests in `unittest` Style

Write every new or modified Python test as a `unittest.TestCase` or `unittest.IsolatedAsyncioTestCase` subclass. Do not write bare `def test_*` functions, plain classes without `TestCase`, `@pytest.fixture`, `@pytest.mark.parametrize`, `@pytest.mark.asyncio`, or bare `assert` statements.

Do not convert untouched existing test files unless explicitly asked.

## Compatibility with `pytest` and Coverage

Tests live under `fastapi_startkit/tests/` and are executed with `uv run pytest`.

- `pytest` natively discovers and runs `unittest.TestCase` and `unittest.IsolatedAsyncioTestCase` subclasses, and `pytest-cov` (`fail_under = 80`) collects coverage from them identically.
- `pyproject.toml` sets `asyncio_mode = "auto"`, which does not drive `IsolatedAsyncioTestCase`. `IsolatedAsyncioTestCase` runs each `async def test_*` on its own event loop; never add `@pytest.mark.asyncio`.
- `unittest.TestCase` methods cannot accept pytest fixture arguments. Session autouse fixtures (such as `tests/conftest.py`'s `init_app`) still run automatically under `pytest`.
- `pyproject.toml` turns `Application(env=...)` and `Logger` `DeprecationWarning`s into errors. Do not pass `env=` to `Application(...)`, and use `Log` instead of `Logger`.
- **Sole exception:** Playwright browser tests subclassing `fastapi_startkit.playwright.BrowserTestCase` (ADR 065) must remain on `BrowserTestCase`'s session event loop rather than inheriting `IsolatedAsyncioTestCase`.

## Naming and Structure

- **Files:** `fastapi_startkit/tests/<area>/test_<subject>.py`
- **Sync test classes:** `class Test<Subject>(unittest.TestCase):`
- **Async (or mixed) test classes:** `class Test<Subject>(unittest.IsolatedAsyncioTestCase):`
- **Test methods:** `def test_<behavior>(self):` or `async def test_<behavior>(self):`
- **Shared base classes and contract mixins:** Do not prefix shared setup bases with `Test` (e.g. `DatabaseTestCase`), and keep reusable contract mixins that define `test_*` methods as plain classes (only concrete subclasses inherit `(SomeContract, IsolatedAsyncioTestCase)`) so `pytest` does not collect the base as a test class.
- **No comments or docstrings:** Per `AGENTS.md` Coding Standards #1, do not add explanatory comments or docstrings in test code. Express intent through test names and structure.

## Reusable Base `TestCase` Classes

Reuse existing base classes and mixins instead of duplicating boilerplate:

| Class / Mixin | Module | Purpose |
|---|---|---|
| `TestCase` | `fastapi_startkit.testing` | `IsolatedAsyncioTestCase` subclass with `get_application()` and `startTestRun` / `asyncStartTestRun` mixin hook dispatch |
| `HttpTestCase` | `fastapi_startkit.fastapi.testing` | `TestCase` subclass providing `httpx.AsyncClient` and `self.get`/`post`/`put`/`patch`/`delete` returning `TestResponse` |
| `DatabaseTransaction`, `RefreshDatabase` | `fastapi_startkit.masoniteorm.testing.transaction` | ORM rollback / migrate-once mixins; place **before** `TestCase` or `IsolatedAsyncioTestCase` in the base class list |
| `TestCase` (SQLite) | `tests.masoniteorm.sqlite.test_case` | `RefreshDatabase, IsolatedAsyncioTestCase` with SQLite DB, schema, migrations, and seeders |
| `TestCase` (Postgres) | `tests.masoniteorm.postgres.test_case` | `RefreshDatabase, IsolatedAsyncioTestCase` for live Postgres tests |
| `TestCase` (MySQL) | `tests.masoniteorm.mysql.test_case` | `IsolatedAsyncioTestCase` for live MySQL tests |

When overriding `setUp` / `asyncSetUp` / `tearDown` / `asyncTearDown` on a subclass, always call `super().setUp()` / `await super().asyncSetUp()` first and `super().tearDown()` / `await super().asyncTearDown()` last.

## Lifecycle, Fixtures, and Isolation

Put shared setup in `setUp` / `asyncSetUp`, helper methods on the `TestCase`, or a reusable base `TestCase` subclass instead of `@pytest.fixture`.

Use Python 3.12's `self.enterContext(...)`, `await self.enterAsyncContext(...)`, `self.addCleanup(...)`, and `self.addAsyncCleanup(...)` so resources and patches always clean up even when `setUp` fails partway through.

| Instead of pytest | Use in `unittest` |
|---|---|
| `@pytest.fixture` | `setUp` / `asyncSetUp` or helper method / base `TestCase` |
| `monkeypatch.setenv` / `delenv` | `self.enterContext(mock.patch.dict(os.environ))` |
| `monkeypatch.setattr` | `self.enterContext(mock.patch.object(obj, "attr", val))` or `mock.patch(...)` |
| `tmp_path` | `Path(self.enterContext(tempfile.TemporaryDirectory()))` |
| `caplog` | `with self.assertLogs(logger, level=...) as cm:` / `self.assertNoLogs(...)` |
| `capsys` | `self.enterContext(contextlib.redirect_stdout(io.StringIO()))` |
| `pytest.raises(Exc, match=...)` | `with self.assertRaises(Exc) as ctx:` / `self.assertRaisesRegex(Exc, ...)` |
| `pytest.warns(Warn)` | `with self.assertWarns(Warn):` / `self.assertWarnsRegex(Warn, ...)` |
| `@pytest.mark.parametrize(...)` | `for ... in cases: with self.subTest(...):` |
| `pytest.skip("reason")` | `self.skipTest("reason")` or `@unittest.skipIf(cond, "reason")` |

If a test replaces `Container._instance` or creates a fresh `Application(...)`, save and restore `Container._instance` with `self.addCleanup` so singleton state does not leak to later tests.

## Assertions, Mocking, and Parametrization

- Always use `self.assert*` methods (`assertEqual`, `assertNotEqual`, `assertIs`, `assertIsNone`, `assertIsNotNone`, `assertTrue`, `assertFalse`, `assertIn`, `assertNotIn`, `assertIsInstance`, `assertRaises`, `assertRaisesRegex`, `assertAlmostEqual`, `assertCountEqual`).
- Use `unittest.mock` (`MagicMock`, `AsyncMock`, `patch`, `patch.object`, `patch.dict`). Prefer `self.enterContext(mock.patch(...))` in `setUp` / `asyncSetUp` or `with mock.patch(...):` inside a test method.
- Use `self.subTest(...)` for parameterized cases so every case executes and reports its inputs on failure.

## Examples

### Avoid (bare pytest style)

```python
@pytest.fixture
def store(tmp_path):
    return FileStore(tmp_path / "cache")


@pytest.mark.parametrize("key,value", [("a", 1), ("b", None)])
async def test_round_trip(store, key, value):
    assert await store.put(key, value, 60) is True
    assert await store.get(key) == value
```

### Prefer (`unittest` style)

```python
import os
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, mock

from fastapi_startkit.cache import MISSING, FileStore


class TestFileStore(IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ))
        self.time = self.enterContext(mock.patch("time.time", return_value=1_000_000.0))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = FileStore(self.root / "cache")

    async def test_round_trip(self):
        cases = [("a", 1), ("b", None)]
        for key, value in cases:
            with self.subTest(key=key, value=value):
                self.assertIs(await self.store.put(key, value, 60), True)
                self.assertEqual(await self.store.get(key), value)

    async def test_missing_key_returns_sentinel(self):
        self.assertIs(await self.store.get("absent"), MISSING)
```

## Running Tests

Run all commands from inside `fastapi_startkit/`:

```bash
uv run pytest tests/cache/test_file_store.py -v
uv run pytest tests/cache/test_file_store.py::TestFileStore::test_round_trip -v
uv run pytest --ignore=tests/masoniteorm/postgres --cov --cov-report=term-missing
```
