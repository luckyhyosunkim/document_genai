import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import suppress
from uuid import UUID

from fastapi import HTTPException, Request
from openai import OpenAIError
from pydantic_ai.exceptions import AgentRunError, UnexpectedModelBehavior
from sqlalchemy.exc import SQLAlchemyError

from app.chat.orchestrator import prepare_reply
from app.chat.progress import RetrievalError, TurnStage
from app.chat.schemas import CitationPart, UIMessage
from app.database.chats import save_turn
from app.grounding.validator import GroundingError

logger = logging.getLogger(__name__)

STREAM_HEADER = "x-vercel-ai-ui-message-stream"
DONE = "data: [DONE]\n\n"
KEEPALIVE_SECONDS = 10
DELTA_SIZE = 256
TURN_ERRORS = {
    "retrieval_failed": "Could not search the SEC filings. Try again.",
    "grounding_failed": "Could not verify the answer against the filings. Try again or narrow the question.",
    "generation_failed": "Could not prepare a reply. Try again.",
    "save_unconfirmed": "Could not confirm this turn. Reload history or retry.",
}


def _event(kind: str, **fields: object) -> str:
    return f"data: {json.dumps({'type': kind, **fields})}\n\n"


def _status(stage: TurnStage) -> str:
    return _event("data-turn-status", transient=True, data={"stage": stage})


def _error_frames(code: str) -> tuple[str, str, str]:
    return (
        _event("data-turn-error", transient=True, data={"code": code}),
        _event("error", errorText=TURN_ERRORS[code]),
        DONE,
    )


def _generation_error(exc: Exception) -> str:
    if isinstance(exc, (RetrievalError, SQLAlchemyError)):
        return "retrieval_failed"
    if isinstance(exc, (GroundingError, UnexpectedModelBehavior)):
        return "grounding_failed"
    return "generation_failed"


async def stream_reply(
    request: Request,
    thread_id: UUID,
    owner: UUID,
    token: str,
    user: UIMessage,
    saved: UIMessage | None,
) -> AsyncIterator[str]:
    reply = saved
    if reply is None:
        yield ": preparing reply\n\n"
        progress: asyncio.Queue[TurnStage | None] = asyncio.Queue()
        task = asyncio.create_task(
            prepare_reply(token, thread_id, user, progress.put_nowait)
        )
        task.add_done_callback(lambda _: progress.put_nowait(None))
        try:
            previous = None
            while True:
                try:
                    stage = await asyncio.wait_for(
                        progress.get(), timeout=KEEPALIVE_SECONDS
                    )
                except TimeoutError:
                    if await request.is_disconnected():
                        return
                    yield ": preparing reply\n\n"
                    continue
                if await request.is_disconnected():
                    return
                if stage is None:
                    break
                if stage != previous:
                    yield _status(stage)
                    previous = stage
            candidate = task.result()
        except (
            AgentRunError,
            OpenAIError,
            SQLAlchemyError,
            ValueError,
            HTTPException,
            TimeoutError,
            RetrievalError,
        ) as exc:
            logger.warning(
                "Chat generation failed for thread %s (%s)",
                thread_id,
                type(exc).__name__,
            )
            for frame in _error_frames(_generation_error(exc)):
                yield frame
            return
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

        if await request.is_disconnected():
            return
        yield _status("saving")
        if await request.is_disconnected():
            return
        try:
            # A concurrent retry may have committed a different, already verified reply.
            reply = await save_turn(thread_id, owner, user, candidate)
        except (HTTPException, ValueError) as exc:
            logger.warning(
                "Chat commit failed for thread %s (%s)", thread_id, type(exc).__name__
            )
            for frame in _error_frames("save_unconfirmed"):
                yield frame
            return

    yield _event("start", messageId=reply.id)
    for index, part in enumerate(reply.parts):
        if isinstance(part, CitationPart):
            yield f"data: {part.model_dump_json()}\n\n"
            continue
        text_id = f"{reply.id}:{index}"
        yield _event("text-start", id=text_id)
        for offset in range(0, len(part.text), DELTA_SIZE):
            yield _event(
                "text-delta", id=text_id, delta=part.text[offset : offset + DELTA_SIZE]
            )
        yield _event("text-end", id=text_id)
    yield _event("finish", finishReason="stop")
    yield DONE
