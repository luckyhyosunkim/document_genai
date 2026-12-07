from itertools import pairwise
from uuid import NAMESPACE_URL, UUID, uuid5

from app.assistant.agent import answer_question
from app.chat.progress import ReportProgress
from app.chat.schemas import UIMessage
from app.database.chats import read_recent_history


async def prepare_reply(
    token: str, thread_id: UUID, user_message: UIMessage, report: ReportProgress
) -> UIMessage:
    report("reading")
    recent = await read_recent_history(token, thread_id)
    history = [
        message
        for user, assistant in pairwise(recent)
        if user.role == "user" and assistant.role == "assistant"
        for message in (user, assistant)
    ]
    parts = await answer_question(user_message.content, history, report)
    return UIMessage(
        id=str(
            uuid5(NAMESPACE_URL, f"document-genai/chat/{thread_id}/{user_message.id}")
        ),
        role="assistant",
        parts=parts,
    )
