import json
import unittest
from typing import Any, cast

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage, ToolCall, ToolMessage
from langchain_core.outputs import ChatGenerationChunk
from langchain_core.tools import ToolException, tool
from pydantic import Field

from fastapi_startkit.ai import AIConfig, VercelDataProtocol, max_steps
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
        if isinstance(message, AIMessageChunk):
            yield ChatGenerationChunk(message=message)
            return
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
    return f"{role}: 120k"


@tool
def broken_lookup(role: str) -> str:
    """Look up a role, but the backing service is down."""
    raise RuntimeError("connection to postgres://admin:s3cret@db failed")


@tool
def picky_lookup(role: str) -> str:
    """Look up a role, rejecting ones it does not know."""
    raise ToolException(f"Unknown role {role!r}; try 'python'.")


def calls(*specs: tuple[str, str, dict[str, Any]]) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[ToolCall(name=name, args=args, id=call_id, type="tool_call") for name, call_id, args in specs],
    )


def salary_call(call_id: str, role: str = "python") -> AIMessage:
    return calls(("lookup_salary", call_id, {"role": role}))


def malformed_message(call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        invalid_tool_calls=[
            {"name": "lookup_salary", "args": '{"role": }', "id": call_id, "error": None, "type": "invalid_tool_call"}
        ],
    )


def malformed_call(call_id: str) -> AIMessageChunk:
    return AIMessageChunk(
        content="",
        tool_call_chunks=[{"name": "lookup_salary", "args": '{"role": }', "id": call_id, "index": 0}],
    )


@max_steps(3)
class SalaryAgent(Agent):
    def tools(self):
        return [lookup_salary, broken_lookup, picky_lookup]


class SingleStepSalaryAgent(Agent):
    def tools(self):
        return [lookup_salary, broken_lookup]


class AfterHook:
    def __init__(self, seen: list[Any]) -> None:
        self.seen = seen

    def handle(self, model, handler):
        return handler(model).then(self.seen.append)


def parts_of(body: str) -> list[Any]:
    payloads = [line.removeprefix("data: ") for line in body.split("\n\n") if line]
    return [payload if payload == "[DONE]" else json.loads(payload) for payload in payloads]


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

    async def vercel_parts(self, agent: Agent, message: str) -> list[Any]:
        return parts_of("".join([frame async for frame in VercelDataProtocol().encode(agent.stream(message))]))

    async def test_stream_feeds_tool_output_back_to_the_model(self):
        model = self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])

        events = [event async for event in SalaryAgent().stream("salary?")]

        kinds = [event["event"] for event in events]
        self.assertEqual(kinds.count("on_chat_model_start"), 2)
        self.assertEqual(kinds[-1], "on_chat_model_end")
        second_call = model.seen[1]
        self.assertIsInstance(second_call[-1], ToolMessage)
        self.assertEqual(second_call[-1].content, "python: 120k")
        self.assertEqual(second_call[-2].tool_calls[0]["id"], "c1")

    async def test_stream_emits_a_step_per_model_call(self):
        self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])

        parts = await self.vercel_parts(SalaryAgent(), "salary?")

        types = [part if part == "[DONE]" else part["type"] for part in parts]
        self.assertEqual(types.count("start-step"), 2)
        self.assertEqual(types.count("finish-step"), 2)
        self.assertLess(types.index("tool-output-available"), types.index("text-delta"))
        self.assertEqual(types[-2:], ["finish", "[DONE]"])

    async def test_stream_feeds_back_parallel_tool_calls(self):
        model = self.fake(
            SalaryAgent,
            [
                calls(("lookup_salary", "p1", {"role": "python"}), ("lookup_salary", "p2", {"role": "go"})),
                AIMessage(content="Both are 120k."),
            ],
        )

        parts = await self.vercel_parts(SalaryAgent(), "compare")

        outputs = [part for part in parts if part != "[DONE]" and part["type"] == "tool-output-available"]
        self.assertEqual(
            [(o["toolCallId"], o["output"]) for o in outputs], [("p1", "python: 120k"), ("p2", "go: 120k")]
        )
        fed_back = [m for m in model.seen[1] if isinstance(m, ToolMessage)]
        self.assertEqual([(m.tool_call_id, m.content) for m in fed_back], [("p1", "python: 120k"), ("p2", "go: 120k")])

    async def test_stream_feeds_tool_exceptions_back_as_error_results(self):
        model = self.fake(
            SalaryAgent, [calls(("broken_lookup", "b1", {"role": "python"})), AIMessage(content="It is down.")]
        )

        parts = await self.vercel_parts(SalaryAgent(), "salary?")

        error = model.seen[1][-1]
        self.assertIsInstance(error, ToolMessage)
        self.assertEqual((error.tool_call_id, error.status), ("b1", "error"))
        self.assertEqual(error.content, "Error: tool 'broken_lookup' failed.")
        self.assertEqual(parts[-2:], [{"type": "finish"}, "[DONE]"])

    async def test_stream_feeds_unknown_tool_names_back_as_error_results(self):
        model = self.fake(SalaryAgent, [calls(("missing_tool", "m1", {})), AIMessage(content="Sorry.")])

        events = [event async for event in SalaryAgent().stream("salary?")]

        self.assertEqual([event["event"] for event in events].count("on_chat_model_start"), 2)
        error = model.seen[1][-1]
        self.assertEqual((error.tool_call_id, error.status), ("m1", "error"))
        self.assertIn("missing_tool", error.content)

    async def test_stream_answers_malformed_tool_calls_before_the_next_model_call(self):
        model = self.fake(SalaryAgent, [malformed_call("x1"), AIMessage(content="Retrying.")])

        parts = await self.vercel_parts(SalaryAgent(), "salary?")

        assistant, answer = model.seen[1][-2], model.seen[1][-1]
        self.assertEqual([call["id"] for call in assistant.invalid_tool_calls], ["x1"])
        self.assertIsInstance(answer, ToolMessage)
        self.assertEqual((answer.tool_call_id, answer.status), ("x1", "error"))
        outputs = [part for part in parts if part != "[DONE]" and part["type"] == "tool-output-available"]
        self.assertEqual([output["toolCallId"] for output in outputs], ["x1"])

    async def test_single_step_agent_still_raises_tool_exceptions(self):
        self.fake(SingleStepSalaryAgent, [calls(("broken_lookup", "b1", {"role": "python"}))])

        with self.assertRaises(RuntimeError):
            [event async for event in SingleStepSalaryAgent().stream("salary?")]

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

    async def test_middleware_after_hook_sees_every_step_of_a_stream(self):
        self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])
        seen: list[Any] = []
        agent = SalaryAgent()
        agent.middleware = lambda: [AfterHook(seen)]

        parts = await self.vercel_parts(agent, "salary?")

        types = [part if part == "[DONE]" else part["type"] for part in parts]
        self.assertEqual(types.count("start-step"), 2)
        self.assertEqual(seen, ["python: 120kAbout 120k."])

    async def test_prompt_feeds_tool_output_back_to_the_model(self):
        model = self.fake(SalaryAgent, [salary_call("c1"), AIMessage(content="About 120k.")])

        result = await SalaryAgent().prompt("salary?")

        self.assertEqual([m.type for m in result["messages"]], ["human", "ai", "tool", "ai"])
        self.assertEqual(ai_state.text(result), "About 120k.")
        self.assertEqual(model.seen[1][-1].content, "python: 120k")

    async def test_prompt_stops_at_max_steps(self):
        model = self.fake(SalaryAgent, [salary_call("c1"), salary_call("c2"), salary_call("c3"), salary_call("c4")])

        result = await SalaryAgent().prompt("salary?")

        self.assertEqual(len(model.seen), 3)
        self.assertEqual([m.type for m in result["messages"]], ["human", "ai", "tool", "ai", "tool", "ai", "tool"])

    async def test_prompt_feeds_tool_exceptions_back_as_error_results(self):
        model = self.fake(
            SalaryAgent, [calls(("broken_lookup", "b1", {"role": "python"})), AIMessage(content="It is down.")]
        )

        result = await SalaryAgent().prompt("salary?")

        self.assertEqual(ai_state.text(result), "It is down.")
        self.assertEqual(model.seen[1][-1].status, "error")

    async def test_stream_never_sends_unexpected_exception_text(self):
        model = self.fake(
            SalaryAgent, [calls(("broken_lookup", "b1", {"role": "python"})), AIMessage(content="It is down.")]
        )

        body = "".join([frame async for frame in VercelDataProtocol().encode(SalaryAgent().stream("salary?"))])

        self.assertNotIn("s3cret", body)
        self.assertNotIn("postgres://", body)
        self.assertNotIn("s3cret", str(model.seen[1]))
        self.assertIn("tool 'broken_lookup' failed.", body)

    async def test_tool_exceptions_meant_for_the_model_keep_their_message(self):
        model = self.fake(
            SalaryAgent, [calls(("picky_lookup", "k1", {"role": "cobol"})), AIMessage(content="Trying python.")]
        )

        [event async for event in SalaryAgent().stream("salary?")]

        self.assertEqual(model.seen[1][-1].content, "Error: Unknown role 'cobol'; try 'python'.")

    async def test_prompt_tool_events_match_a_malformed_call_by_id(self):
        self.fake(SalaryAgent, [malformed_message("x1"), salary_call("c2"), AIMessage(content="About 120k.")])

        result = await SalaryAgent().prompt("salary?")

        events = ai_state.tool_events(result)
        self.assertEqual(
            [(event["id"], event["name"]) for event in events], [("x1", "lookup_salary"), ("c2", "lookup_salary")]
        )
        self.assertEqual(events[1]["content"], "python: 120k")
        self.assertTrue(events[0]["content"].startswith("Error:"))

    async def test_transcript_records_the_malformed_call_and_its_answer(self):
        self.fake(SalaryAgent, [malformed_message("x1"), AIMessage(content="Retrying.")])
        runner = SalaryAgent().runner()

        await runner.run("salary?")

        entries = runner._transcript
        self.assertEqual([entry["type"] for entry in entries], ["ai", "tool_response", "ai"])
        self.assertEqual([call["id"] for call in entries[0]["invalid_tool_calls"]], ["x1"])
        self.assertTrue(entries[1]["content"].startswith("Error:"))
