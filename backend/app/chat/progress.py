from collections.abc import Callable
from typing import Literal

TurnStage = Literal[
    "reading", "preparing", "searching", "reviewing", "checking", "saving"
]
ReportProgress = Callable[[TurnStage], None]


def ignore_progress(stage: TurnStage) -> None:
    pass


class RetrievalError(RuntimeError):
    pass
