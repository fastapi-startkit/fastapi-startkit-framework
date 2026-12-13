import ast
from pathlib import Path
from types import SimpleNamespace

import pytest
from cleo.testers.command_tester import CommandTester

from fastapi_startkit.console import queue_install_command
from fastapi_startkit.console.install_command import InstallCommand
from fastapi_startkit.console.queue_install_command import QueueInstallCommand

BOOTSTRAP = """from pathlib import Path

from fastapi_startkit import Application

app = Application(
    base_path=Path(__file__).resolve().parent.parent,
    providers=[],
)
"""


def run(base_path: Path, args: str = "") -> CommandTester:
    command = QueueInstallCommand()
    command.set_container(SimpleNamespace(base_path=base_path))  # type: ignore[arg-type]
    tester = CommandTester(command)
    tester.execute(args)
    return tester


@pytest.fixture
def app(tmp_path):
    (tmp_path / "bootstrap").mkdir()
    (tmp_path / "bootstrap/application.py").write_text(BOOTSTRAP)
    return tmp_path


@pytest.fixture(autouse=True)
def taskiq_installed(monkeypatch):
    monkeypatch.setattr(queue_install_command, "find_spec", lambda name: object())


def test_is_an_install_command_named_queue_install():
    assert issubclass(QueueInstallCommand, InstallCommand)
    assert QueueInstallCommand.name == "queue:install"


def test_publishes_files_and_registers_provider(app):
    tester = run(app)

    assert tester.status_code == 0
    for path in (
        "config/queue.py",
        "providers/queue_provider.py",
        "commands/queue_work_command.py",
        "commands/__init__.py",
        "worker.py",
        "tasks/example_task.py",
        "tasks/__init__.py",
    ):
        ast.parse((app / path).read_text())
    assert "manages_http_lifespan = True" in (app / "providers/queue_provider.py").read_text()
    bootstrap = (app / "bootstrap/application.py").read_text()
    assert "providers=[(QueueProvider, QueueConfig)]" in bootstrap
    assert "from providers.queue_provider import QueueProvider" in bootstrap
    assert "from config.queue import QueueConfig" in bootstrap
    assert "QUEUE_DRIVER=redis" in tester.io.fetch_output()


def test_worker_option_disables_http_lifespan(app):
    run(app, "--worker")

    assert "manages_http_lifespan = False" in (app / "providers/queue_provider.py").read_text()


def test_second_run_changes_nothing(app):
    run(app)
    snapshot = {path: path.read_text() for path in app.rglob("*.py")}

    tester = run(app)

    assert tester.status_code == 0
    assert {path: path.read_text() for path in app.rglob("*.py")} == snapshot
    output = tester.io.fetch_output()
    assert "already exists, skipped" in output
    assert "already registered" in output


def test_keeps_existing_package_markers_and_force_overwrites_config(app):
    (app / "tasks").mkdir()
    (app / "tasks/__init__.py").write_text("# mine\n")
    (app / "config").mkdir()
    (app / "config/queue.py").write_text("old")

    run(app)
    assert (app / "tasks/__init__.py").read_text() == "# mine\n"
    assert (app / "config/queue.py").read_text() == "old"

    run(app, "--force")
    assert "QueueConfig" in (app / "config/queue.py").read_text()


def test_missing_bootstrap_reports_manual_steps(tmp_path):
    tester = run(tmp_path)

    assert tester.status_code == 1
    assert "Register QueueProvider manually" in tester.io.fetch_error()
    assert (tmp_path / "config/queue.py").exists()


def test_suggests_dependencies_when_taskiq_is_missing(app, monkeypatch):
    monkeypatch.setattr(queue_install_command, "find_spec", lambda name: None)

    output = run(app).io.fetch_output()

    assert 'uv add "taskiq>=0.11,<1" "taskiq-redis>=1,<2"' in output
