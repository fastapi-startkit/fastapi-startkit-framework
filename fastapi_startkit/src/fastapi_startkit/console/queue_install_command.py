from importlib.resources import files
from importlib.util import find_spec
from string import Template
from typing import ClassVar, override

from cleo.helpers import option
from cleo.io.inputs.option import Option

from fastapi_startkit.console.install_command import InstallCommand, ProviderEntry
from fastapi_startkit.installer.plan import define_queue


class QueueInstallCommand(InstallCommand):
    name = "queue:install"
    description = "Publish the queue config, provider, worker and example task, and register QueueProvider."

    providers = (ProviderEntry.of("providers.queue_provider.QueueProvider", "config.queue.QueueConfig"),)

    options: ClassVar[list[Option]] = [
        *InstallCommand.options,
        option("worker", "w", description="Install for a worker-only app without an HTTP server."),
    ]

    @override
    def handle(self) -> int:
        status = super().handle()
        if status == 0:
            self.next_steps()
        return status

    @override
    def publish(self) -> int:
        section = define_queue(web=True)
        substitutions = {"manages_http_lifespan": str(not self.option("worker"))}
        stubs = files("fastapi_startkit.installer").joinpath("stubs")
        for destination, stub in section.templates.items():
            content = stubs.joinpath(f"{stub}.stub").read_text(encoding="utf-8")
            self.publish_file(destination, Template(content).substitute(substitutions))
        for destination, content in section.files.items():
            if not (self.base_path / destination).exists():
                self.publish_file(destination, content)
        return 0

    def next_steps(self) -> None:
        section = define_queue()
        self.line("")
        self.line("Next steps:")
        if find_spec("taskiq") is None or find_spec("taskiq_redis") is None:
            deps = " ".join(f'"{dependency}"' for dependency in section.dependencies)
            self.line(f"  Install the queue dependencies: <info>uv add {deps}</info>")
        self.line("  Add to .env:")
        for key, value in section.environment.items():
            self.line(f"    {key}={value}")
        self.line("  Start the worker: <info>uv run python artisan queue:work</info>")
