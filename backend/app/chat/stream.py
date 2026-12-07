import asyncio
import json
import logging
from collections.abc import AsyncIterator
from contextlib import suppress
from uuid import UUID

from fastapi import HTTPException, Request
from openai import OpenAIError
from pydantic_ai.exceptions import AgentRunError
from sqlalchemy.exc import SQLAlchemyError

from app.chat.orchestrator import prepare_reply
from app.chat.schemas import CitationPart, UIMessage
from app.database.chats import save_turn

logger = logging.getLogger(__name__)

STREAM_HEADER = "x-vercel-ai-ui-message-stream"
DONE = "data: [DONE]\n\n"
KEEPALIVE_SECONDS = 10
DELTA_SIZE = 256


def _event(kind: str, **fields: object) -> str:
    return f"data: {json.dumps({'type': kind, **fields})}\n\n"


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
        task = asyncio.create_task(prepare_reply(token, thread_id, user))
        try:
            while not (await asyncio.wait({task}, timeout=KEEPALIVE_SECONDS))[0]:
                if await request.is_disconnected():
                    return
                yield ": preparing reply\n\n"
            candidate = task.result()
        except (
            AgentRunError,
            OpenAIError,
            SQLAlchemyError,
            ValueError,
            HTTPException,
            TimeoutError,
        ) as exc:
            logger.warning(
                "Chat generation failed for thread %s (%s)",
                thread_id,
                type(exc).__name__,
            )
            yield _event(
                "error", errorText="Could not prepare a verified reply. Please retry."
            )
            yield DONE
            return
        finally:
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

        if await request.is_disconnected():
            return
        try:
            # A concurrent retry may have committed a different, already verified reply.
            reply = await save_turn(thread_id, owner, user, candidate)
        except (HTTPException, ValueError) as exc:
            logger.warning(
                "Chat commit failed for thread %s (%s)", thread_id, type(exc).__name__
            )
            yield _event(
                "error",
                errorText="Could not confirm this turn. Reload history or retry.",
            )
            yield DONE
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
