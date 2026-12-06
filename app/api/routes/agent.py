import json
import logging

from fastapi import APIRouter, Request
from sse_starlette.sse import EventSourceResponse

from app.api.dependencies import CurrentUser, PerplexityDep
from app.config import settings
from app.limiter import limiter
from app.models.agent import AgentRequest, StreamEvent

logger = logging.getLogger(__name__)

router = APIRouter(tags=["agent"])


@router.post("/agent")
@limiter.limit(settings.rate_limit)
async def agent(
    request: Request,
    body: AgentRequest,
    service: PerplexityDep,
    user_id: CurrentUser,
) -> EventSourceResponse:
    request.state.user_id = user_id
    logger.info(
        "Agent request from user=%s game=%s name=%s version=%s",
        user_id,
        body.game.id if body.game else None,
        body.game.name if body.game else None,
        body.game.version if body.game else None,
    )

    async def event_generator():
        try:
            async for content in service.stream_agent(
                messages=body.messages,
                effort=body.effort,
                game=body.game,
            ):
                event = StreamEvent(type="content_delta", content=content)
                yield json.dumps(event.model_dump(exclude_none=True))

            done = StreamEvent(type="done")
            yield json.dumps(done.model_dump(exclude_none=True))

        except Exception:
            logger.exception("Streaming error for user=%s", user_id)
            error = StreamEvent(type="error", content="An internal error occurred.")
            yield json.dumps(error.model_dump(exclude_none=True))

    return EventSourceResponse(event_generator())
