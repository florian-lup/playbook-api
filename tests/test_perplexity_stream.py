import asyncio
import logging
import re
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.models.agent import AgentGame, AgentMessage
from app.services.perplexity import (
    PerplexityService,
    agent_instructions,
    answer_text,
    model_input,
)


def _collect(events: list[SimpleNamespace]) -> str:
    async def run() -> str:
        async def stream():
            for event in events:
                yield event

        return "".join([part async for part in answer_text(stream())])

    return asyncio.run(run())


def test_completed_response_logs_the_cost(caplog: pytest.LogCaptureFixture) -> None:
    usage = SimpleNamespace(
        cost=SimpleNamespace(
            currency="USD",
            input_cost=0.01,
            output_cost=0.02,
            tool_calls_cost=0.001,
            cache_read_cost=None,
            cache_creation_cost=None,
            total_cost=0.031,
        ),
        input_tokens=100,
        output_tokens=40,
        total_tokens=140,
        input_tokens_details=SimpleNamespace(
            cache_read_input_tokens=0,
            cache_creation_input_tokens=None,
        ),
        tool_calls_details={
            "search_web": SimpleNamespace(
                invocation=1,
                cost_usd=0.001,
                token_usage=None,
            )
        },
    )
    with caplog.at_level(logging.INFO, logger="app.services.perplexity"):
        assert (
            _collect(
                [
                    SimpleNamespace(
                        type="response.completed",
                        response=SimpleNamespace(
                            id="resp_1",
                            status="completed",
                            effort="medium",
                            preset="medium",
                            service_tier=None,
                            usage=usage,
                        ),
                    )
                ]
            )
            == ""
        )
    assert "── cost" in caplog.text
    assert "total: $0.031 USD" in caplog.text
    assert "input: $0.01" in caplog.text
    assert "output: $0.02" in caplog.text
    assert "tools: $0.001" in caplog.text
    assert "tokens: 100 in, 40 out, 140 total" in caplog.text
    assert "search_web: 1 calls, $0.001" in caplog.text


def test_reasoning_steps_are_logged(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="app.services.perplexity"):
        assert (
            _collect(
                [
                    SimpleNamespace(
                        type="response.reasoning.started",
                        thought="Planning the search.",
                    ),
                    SimpleNamespace(
                        type="response.reasoning.search_queries",
                        queries=["wow forever maraudon"],
                        thought="Need the dungeon location.",
                    ),
                    SimpleNamespace(
                        type="response.reasoning.fetch_url_queries",
                        urls=["https://example.com/m"],
                        thought="Open the guide.",
                    ),
                    SimpleNamespace(
                        type="response.reasoning.stopped",
                        thought=None,
                    ),
                    SimpleNamespace(type="response.output_text.delta", delta="Ok"),
                ]
            )
            == "Ok"
        )
    assert "── run" in caplog.text
    assert "reasoning started" in caplog.text
    assert "thought: Planning the search." in caplog.text
    assert "thought: Need the dungeon location." in caplog.text
    assert "thought: Open the guide." in caplog.text
    assert "reasoning stopped" in caplog.text


def test_answer_text_drops_citations_and_ignores_search_events() -> None:
    text = _collect(
        [
            SimpleNamespace(
                type="response.reasoning.search_queries",
                queries=["wow forever maraudon"],
            ),
            SimpleNamespace(
                type="response.reasoning.search_results",
                results=[
                    SimpleNamespace(title="Maraudon", url="https://example.com/m")
                ],
            ),
            SimpleNamespace(type="response.output_text.delta", delta="Fire [1] "),
            SimpleNamespace(type="response.output_text.delta", delta="still works."),
            SimpleNamespace(type="response.completed"),
        ]
    )
    assert text == "Fire still works."


def test_stream_agent_uses_the_fast_preset(caplog: pytest.LogCaptureFixture) -> None:
    class Responses:
        def __init__(self) -> None:
            self.kwargs: dict[str, object] | None = None

        async def create(self, **kwargs: object) -> object:
            self.kwargs = kwargs

            async def events():
                yield SimpleNamespace(type="response.output_text.delta", delta="Ok")

            return events()

    responses = Responses()
    service = PerplexityService(SimpleNamespace(responses=responses))  # type: ignore[arg-type]

    async def run() -> str:
        return "".join(
            [
                part
                async for part in service.stream_agent(
                    [AgentMessage(role="user", content="Where is Maraudon?")],
                    effort="fast",
                )
            ]
        )

    with caplog.at_level(logging.INFO, logger="app.services.perplexity"):
        assert asyncio.run(run()) == "Ok"
    assert responses.kwargs == {
        "effort": "fast",
        "instructions": agent_instructions("fast", None),
        "input": [{"type": "message", "role": "user", "content": "Where is Maraudon?"}],
        "stream": True,
        "store": False,
    }
    instructions = str(responses.kwargs["instructions"])
    assert "## Game" not in instructions
    assert "{{game}}" not in instructions
    assert instructions.startswith("## Role")
    assert "instructions: docs/fast-prompt.md" in caplog.text


def test_stream_agent_adds_the_game_as_context(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Responses:
        def __init__(self) -> None:
            self.kwargs: dict[str, object] | None = None

        async def create(self, **kwargs: object) -> object:
            self.kwargs = kwargs

            async def events():
                yield SimpleNamespace(type="response.output_text.delta", delta="Ok")

            return events()

    responses = Responses()
    service = PerplexityService(SimpleNamespace(responses=responses))  # type: ignore[arg-type]
    game = AgentGame(
        id=" 356875762940379136 ",
        name=" World of Warcraft ",
        version=" 12.1.5 ",
    )

    messages = [
        AgentMessage(role="user", content="Where is Maraudon?"),
        AgentMessage(role="assistant", content="In Desolace."),
        AgentMessage(role="user", content="How do I get there?"),
    ]

    async def run() -> None:
        async for _part in service.stream_agent(messages, effort="low", game=game):
            pass

    with caplog.at_level(logging.INFO, logger="app.services.perplexity"):
        asyncio.run(run())
    assert responses.kwargs is not None
    assert responses.kwargs["effort"] == "low"
    assert "instructions: docs/effort-prompts.md" in caplog.text
    assert responses.kwargs["input"] == [
        {"type": "message", "role": "user", "content": "Where is Maraudon?"},
        {"type": "message", "role": "assistant", "content": "In Desolace."},
        {"type": "message", "role": "user", "content": "How do I get there?"},
    ]
    instructions = str(responses.kwargs["instructions"])
    assert re.fullmatch(r"Today is \d{4}-\d{2}-\d{2}\.", instructions.splitlines()[0])
    assert "{{current_date}}" not in instructions
    assert "expert gaming research assistant" in instructions
    assert "## Role" not in instructions
    assert (
        "Search and answer only for World of Warcraft version 12.1.5. "
        "Every search query must include that game and version. "
        "Never send the user's words alone."
    ) in instructions
    assert "{{game}}" not in instructions
    assert model_input(messages)[0]["content"] == "Where is Maraudon?"


@pytest.mark.parametrize("effort", ["low", "medium", "high", "xhigh", "ultra"])
def test_other_efforts_use_the_research_prompt(effort: str) -> None:
    instructions = agent_instructions(effort, None)
    assert instructions.startswith("Today is ")
    assert "{{current_date}}" not in instructions
    assert "## Game" not in instructions
    assert "expert gaming research assistant" in instructions


def test_instructions_without_version() -> None:
    game = AgentGame(id="1", name="Dota 2")
    for effort in ("fast", "medium"):
        instructions = agent_instructions(effort, game)
        assert (
            "Search and answer only for Dota 2. "
            "Every search query must include that game. "
            "Never send the user's words alone."
        ) in instructions
        assert "{{game}}" not in instructions
        assert "version {{version}}" not in instructions


def test_blank_game_version_is_absent() -> None:
    game = AgentGame(id="1", name="Dota 2", version="  ")
    assert game.version is None


def test_blank_game_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        AgentGame(id="1", name="  ")


def test_failed_response_raises() -> None:
    with pytest.raises(RuntimeError, match="nope"):
        _collect([SimpleNamespace(type="response.failed", error="nope")])
