import asyncio
import json
import unittest
from typing import cast

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolCall, ToolMessage
from langchain_core.outputs import ChatGenerationChunk
from langchain_core.tools import tool
from pydantic import Field

from fastapi_startkit.ai import AIConfig, VercelDataProtocol, max_steps, turn_timeout
from fastapi_startkit.ai import state as ai_state
from fastapi_startkit.ai.agent import Agent
from fastapi_startkit.ai.ai import Ai
from fastapi_startkit.application import app

pytest.importorskip("langchain.chat_models")


class RecordingToolFake(GenericFakeChatModel):
    seen: list[list[BaseMessage]] = Field(default_factory=list)

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        message = cast(AIMessage, next(self.messages))
        if message.content:
            yield ChatGenerationChunk(message=AIMessageChunk(content=message.content, id=message.id))
        if message.tool_calls:
            chunks = [
                {"name": c["name"], "args": json.dumps(c.get("args", {})), "id": c.get("id"), "index": i}
                for i, c in enumerate(message.tool_calls)
            ]
            yield ChatGenerationChunk(message=AIMessageChunk(content="", tool_call_chunks=chunks, id=message.id))

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(list(messages))
        return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)


@tool
def lookup_salary(role: str) -> str:
    """Look up the typical salary for a role."""
    return "120k"


@tool
async def slow_lookup(role: str) -> str:
    """Look up a role slowly."""
    await asyncio.sleep(1)
    return "late"


def salary_call(call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[ToolCall(name="lookup_salary", args={"role": "python"}, id=call_id, type="tool_call")],
    )


@max_steps(3)
class SalaryAgent(Agent):
    def tools(self):
        return [lookup_salary]


class SingleStepSalaryAgent(Agent):
    def tools(self):
        return [lookup_salary]


@turn_timeout(0.05)
class SlowAgent(Agent):
    def tools(self):
        return [slow_lookup]


class TestAgentMultiStep(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        container = app()
        container.bind("ai", AIConfig())
        container.make("config").set("ai", AIConfig())
        self.addCleanup(Ai.reset_fakes)

    def fake(self, agent_cls: type[Agent], turns: list[AIMessage]) -> RecordingToolFake:
        model = RecordingToolFake(messages=iter(turns))
        Ai._fakes[agent_cls.__name__] = model
        return model

    async def test_stream_feeds_tool_output_back_to_the_model(self):
        model = self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])

        events = [event async for event in SalaryAgent().stream("salary?")]

        kinds = [event["event"] for event in events]
        self.assertEqual(kinds.count("on_chat_model_start"), 2)
        self.assertEqual(kinds[-1], "on_chat_model_end")
        second_call = model.seen[1]
        self.assertIsInstance(second_call[-1], ToolMessage)
        self.assertEqual(second_call[-1].content, "120k")
        self.assertEqual(second_call[-2].tool_calls[0]["id"], "c1")

    async def test_stream_emits_a_step_per_model_call(self):
        self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])

        body = "".join([frame async for frame in VercelDataProtocol().encode(SalaryAgent().stream("salary?"))])

        parts = [
            json.loads(line.removeprefix("data: ")) for line in body.split("\n\n") if line and "[DONE]" not in line
        ]
        types = [part["type"] for part in parts]
        self.assertEqual(types.count("start-step"), 2)
        self.assertEqual(types.count("finish-step"), 2)
        self.assertLess(types.index("tool-output-available"), types.index("text-delta"))
        self.assertEqual(types[-1], "finish")

    async def test_stream_stops_at_max_steps(self):
        model = self.fake(SalaryAgent, [salary_call("c1"), salary_call("c2"), salary_call("c3"), salary_call("c4")])

        events = [event async for event in SalaryAgent().stream("salary?")]

        kinds = [event["event"] for event in events]
        self.assertEqual(kinds.count("on_chat_model_start"), 3)
        self.assertEqual(kinds[-1], "on_tool_end")
        self.assertEqual(len(model.seen), 3)

    async def test_default_max_steps_keeps_a_single_model_call(self):
        model = self.fake(SingleStepSalaryAgent, [salary_call("c1")])

        events = [event async for event in SingleStepSalaryAgent().stream("salary?")]

        self.assertEqual([event["event"] for event in events].count("on_chat_model_start"), 1)
        self.assertEqual(events[-1]["event"], "on_tool_end")
        self.assertEqual(len(model.seen), 1)

    async def test_prompt_feeds_tool_output_back_to_the_model(self):
        model = self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])

        result = await SalaryAgent().prompt("salary?")

        self.assertEqual([m.type for m in result["messages"]], ["human", "ai", "tool", "ai"])
        self.assertEqual(ai_state.text(result), "About 120k.")
        self.assertEqual(model.seen[1][-1].content, "120k")

    async def test_turn_timeout_fails_the_stream(self):
        self.fake(
            SlowAgent,
            [
                AIMessage(
                    content="", tool_calls=[ToolCall(name="slow_lookup", args={"role": "x"}, id="s1", type="tool_call")]
                )
            ],
        )

        body = "".join([frame async for frame in VercelDataProtocol().encode(SlowAgent().stream("salary?"))])

        parts = [line.removeprefix("data: ") for line in body.split("\n\n") if line]
        self.assertEqual(parts[-1], "[DONE]")
        self.assertEqual(json.loads(parts[-2]), {"type": "error", "errorText": "An error occurred."})

    async def test_turn_timeout_bounds_prompt(self):
        self.fake(
            SlowAgent,
            [
                AIMessage(
                    content="", tool_calls=[ToolCall(name="slow_lookup", args={"role": "x"}, id="s1", type="tool_call")]
                )
            ],
        )

        with self.assertRaises(TimeoutError):
            await SlowAgent().prompt("salary?")

    def test_turn_timeout_defaults_to_none(self):
        self.assertIsNone(Agent.turn_timeout)
        self.assertEqual(SlowAgent.turn_timeout, 0.05)
