import logging
from collections.abc import AsyncGenerator, AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from perplexity import AsyncPerplexity

from app.models.agent import AgentGame, AgentMessage
from app.services.answer_cleaner import AnswerCleaner

logger = logging.getLogger(__name__)

_DOCS = Path(__file__).resolve().parents[2] / "docs"
_GAME_LINE = (
    "Search and answer only for {{game}} version {{version}}. "
    "Every search query must include that game and version. "
    "Never send the user's words alone."
)


def _prompt_body(path: Path) -> str:
    """Prompt text inside a markdown code fence."""
    lines = path.read_text(encoding="utf-8").strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines).strip() + "\n"


def _without_game(prompt: str) -> str:
    start = prompt.find("## Game\n")
    if start < 0:
        return prompt
    end = prompt.find("\n## ", start + 1)
    if end < 0:
        return prompt[:start].rstrip() + "\n"
    return prompt[:start] + prompt[end + 1 :]


def _prompt_path(effort: str) -> Path:
    """`fast` uses the short prompt. Every other preset uses the research prompt."""
    name = "fast-prompt.md" if effort == "fast" else "effort-prompts.md"
    return _DOCS / name


def agent_instructions(effort: str, game: AgentGame | None) -> str:
    """System prompt for an effort preset. A detected game replaces the Game section."""
    prompt = _prompt_body(_prompt_path(effort))
    today = datetime.now(UTC).date().isoformat()
    prompt = prompt.replace("{{current_date}}", today)
    if game is None:
        return _without_game(prompt)
    if game.version:
        line = (
            f"Search and answer only for {game.name} version {game.version}. "
            "Every search query must include that game and version. "
            "Never send the user's words alone."
        )
    else:
        line = (
            f"Search and answer only for {game.name}. "
            "Every search query must include that game. "
            "Never send the user's words alone."
        )
    return prompt.replace(_GAME_LINE, line, 1)


def model_input(messages: list[AgentMessage]) -> list[dict[str, str]]:
    """Perplexity input. Messages are sent as written."""
    return [
        {"type": "message", "role": message.role, "content": message.content}
        for message in messages
        if message.role != "system"
    ]


class PerplexityService:
    def __init__(self, client: AsyncPerplexity) -> None:
        self._client = client

    async def stream_agent(
        self,
        messages: list[AgentMessage],
        effort: str,
        game: AgentGame | None = None,
    ) -> AsyncGenerator[str, None]:
        transcript = model_input(messages)
        prompt = _prompt_path(effort)
        instructions = agent_instructions(effort, game)

        _log_request(effort, prompt, transcript, game)

        stream = await self._client.responses.create(
            effort=effort,
            instructions=instructions,
            input=transcript,
            stream=True,
            store=False,
        )
        async for content in answer_text(stream):
            yield content


def _show(value: Any) -> str:
    return "—" if value is None else str(value)


def _money(value: Any) -> str:
    return "—" if value is None else f"${value}"


def _when(created_at: Any) -> str:
    if not isinstance(created_at, int):
        return "—"
    return datetime.fromtimestamp(created_at, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")


def _block(title: str, lines: list[str]) -> None:
    logger.info("── %s %s\n%s", title, "─" * 16, "\n".join(lines))


def _log_request(
    effort: str,
    prompt: Path,
    transcript: list[dict[str, str]],
    game: AgentGame | None,
) -> None:
    lines = [
        f"effort: {effort}",
        f"instructions: {prompt.relative_to(_DOCS.parent).as_posix()}",
        f"messages: {len(transcript)}",
    ]
    if game is not None:
        version = f" {game.version}" if game.version else ""
        lines.append(f"game: {game.name}{version} ({game.id})")
    for item in transcript:
        lines.append(f"{item['role']}: {item['content']}")
    _block("request", lines)


def _log_thought(event: Any) -> None:
    thought = getattr(event, "thought", None)
    if isinstance(thought, str) and thought.strip():
        logger.info("thought: %s", thought.strip())


def _log_completed(response: Any, model: str | None) -> None:
    """Preset fields, then the bill, after the run has finished."""
    _block(
        "preset",
        [
            f"model: {_show(model)}",
            f"effort: {_show(getattr(response, 'effort', None))}",
            f"preset: {_show(getattr(response, 'preset', None))}",
            f"service tier: {_show(getattr(response, 'service_tier', None))}",
            f"prompt cache key: {_show(getattr(response, 'prompt_cache_key', None))}",
            f"id: {_show(getattr(response, 'id', None))}",
            f"status: {_show(getattr(response, 'status', None))}",
            f"created: {_when(getattr(response, 'created_at', None))}",
        ],
    )
    usage = getattr(response, "usage", None)
    cost = getattr(usage, "cost", None)
    details = getattr(usage, "input_tokens_details", None)
    total = _money(getattr(cost, "total_cost", None))
    currency = _show(getattr(cost, "currency", None))
    lines = [
        f"total: {total} {currency}",
        f"input: {_money(getattr(cost, 'input_cost', None))}",
        f"output: {_money(getattr(cost, 'output_cost', None))}",
        f"tools: {_money(getattr(cost, 'tool_calls_cost', None))}",
    ]
    cache_read = getattr(cost, "cache_read_cost", None)
    cache_write = getattr(cost, "cache_creation_cost", None)
    if cache_read is not None:
        lines.append(f"cache read: {_money(cache_read)}")
    if cache_write is not None:
        lines.append(f"cache write: {_money(cache_write)}")
    lines.append(
        "tokens: "
        f"{_show(getattr(usage, 'input_tokens', None))} in, "
        f"{_show(getattr(usage, 'output_tokens', None))} out, "
        f"{_show(getattr(usage, 'total_tokens', None))} total"
    )
    cache_read_tokens = getattr(details, "cache_read_input_tokens", None)
    cache_write_tokens = getattr(details, "cache_creation_input_tokens", None)
    if cache_read_tokens is not None:
        lines.append(f"cache read tokens: {cache_read_tokens}")
    if cache_write_tokens is not None:
        lines.append(f"cache write tokens: {cache_write_tokens}")
    for name, tool in (getattr(usage, "tool_calls_details", None) or {}).items():
        usage_detail = getattr(tool, "token_usage", None)
        tokens = f", tokens {usage_detail}" if usage_detail else ""
        lines.append(
            f"{name}: {_show(getattr(tool, 'invocation', None))} "
            f"calls, {_money(getattr(tool, 'cost_usd', None))}{tokens}"
        )
    _block("cost", lines)


async def answer_text(events: AsyncIterator[Any]) -> AsyncGenerator[str, None]:
    """Yield answer text from an Agent API event stream.

    Search queries, page titles, reasoning steps, and the response cost are
    logged. Citation markers and links are removed before the text is returned.
    """
    cleaner = AnswerCleaner()
    model: str | None = None
    run_open = False

    def run(message: str) -> None:
        nonlocal run_open
        if not run_open:
            logger.info("── run %s", "─" * 16)
            run_open = True
        logger.info("%s", message)

    async for event in events:
        event_type = getattr(event, "type", None)
        if event_type == "response.created":
            response = getattr(event, "response", None)
            model = getattr(response, "model", None)
            continue
        if event_type == "response.completed":
            _log_completed(getattr(event, "response", None), model)
            continue
        if event_type == "response.reasoning.started":
            run("reasoning started")
            _log_thought(event)
            continue
        if event_type == "response.reasoning.stopped":
            run("reasoning stopped")
            _log_thought(event)
            continue
        if event_type == "response.reasoning.search_queries":
            run(f"search queries: {list(event.queries)}")
            _log_thought(event)
            continue
        if event_type == "response.reasoning.search_results":
            run(
                f"search results: {len(event.results)} — "
                + ", ".join(
                    f"{result.title} <{result.url}>" for result in event.results
                )
            )
            _log_thought(event)
            continue
        if event_type == "response.reasoning.fetch_url_queries":
            run(f"fetch urls: {list(event.urls)}")
            _log_thought(event)
            continue
        if event_type == "response.reasoning.fetch_url_results":
            run(
                f"fetch results: {len(event.contents)} — "
                + ", ".join(f"{page.title} <{page.url}>" for page in event.contents)
            )
            _log_thought(event)
            continue
        if event_type == "response.output_text.delta":
            cleaned = cleaner.push(event.delta)
            if cleaned:
                yield cleaned
            continue
        if event_type == "response.failed":
            raise RuntimeError(str(event.error))

    tail = cleaner.finish()
    if tail:
        yield tail
