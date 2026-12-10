from __future__ import annotations

import pytest
from cleo.testers.command_tester import CommandTester

from fastapi_startkit.ai import AIProvider
from fastapi_startkit.application import Application
from fastapi_startkit.container.container import Container
from fastapi_startkit.skills import AISkillProvider
from fastapi_startkit.skills.commands import SkillsCommand
from fastapi_startkit.skills.registry import STUBS_BASE_PATH, SkillRegistry

AI_SKILL_NAME = "fastapi-startkit-ai"


@pytest.fixture(autouse=True)
def restore_container():
    original = Container._instance
    yield
    Container._instance = original


@pytest.fixture
def ai_app(tmp_path):
    return Application(
        base_path=tmp_path,
        providers=[AISkillProvider, AIProvider],
    )


def test_registry_declares_ai_skill_and_stub_exists():
    assert SkillRegistry.skills["ai"] == [".ai/fastapi-startkit/ai/SKILL.md"]
    assert (STUBS_BASE_PATH / "ai" / "SKILL.md").is_file()


def test_registry_get_providers_includes_ai(ai_app):
    assert set(SkillRegistry(ai_app).get_providers()) == {"ai"}


def test_discover_loads_ai_skill_with_meta_muse_documentation(ai_app):
    skills = SkillRegistry(ai_app).discover()

    assert len(skills) == 1
    skill = skills[0]
    assert skill.name == AI_SKILL_NAME
    assert skill.provider_key == "ai"
    assert skill.description

    for token in (
        "META_API_KEY",
        "MODEL_API_KEY",
        "META_BASE_URL",
        "AI_PROVIDER=meta",
        "AI_DEFAULT_IMAGE_PROVIDER=meta",
        "muse-spark-1.3",
        "muse-wonder-1.0",
        "muse-spark-1.1",
        "muse-spark-1.2",
        "muse-ember-1.0",
        "muse-ember-1.1",
        "muse-image-1.0",
        "muse-voice-transcribe-1.0",
        '.provider("meta")',
    ):
        assert token in skill.body


def test_publish_claude_writes_ai_stub_and_claude_skill(ai_app, tmp_path):
    SkillRegistry(ai_app).publish(target="claude")

    assert (tmp_path / ".ai" / "fastapi-startkit" / "ai" / "SKILL.md").is_file()
    claude_skill = tmp_path / ".claude" / "skills" / AI_SKILL_NAME / "SKILL.md"
    assert claude_skill.is_file()
    assert "muse-spark-1.3" in claude_skill.read_text()


def test_publish_gemini_renders_ai_skill(ai_app, tmp_path):
    SkillRegistry(ai_app).publish(target="gemini")

    gemini_file = tmp_path / "GEMINI.md"
    assert gemini_file.is_file()
    content = gemini_file.read_text()
    assert AI_SKILL_NAME in content
    assert "META_API_KEY" in content


def test_skills_list_command_includes_ai_provider(ai_app):
    command = SkillsCommand()
    command.set_container(ai_app)
    tester = CommandTester(command)
    tester.execute("--list", interactive=False)

    assert tester.status_code == 0
    assert "ai" in tester.io.fetch_output()
