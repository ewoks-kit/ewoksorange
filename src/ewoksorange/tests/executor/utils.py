from contextlib import ExitStack
from contextlib import contextmanager
from typing import Iterator


@contextmanager
def assert_none_emitted(qtbot, *signals) -> Iterator[None]:
    """Fail when any of `signals` is emitted within the context."""
    with ExitStack() as stack:
        for signal in signals:
            stack.enter_context(qtbot.assert_not_emitted(signal))
        yield


EXECUTOR_SIGNALS = (
    "submitted",
    "aboutToStart",
    "started",
    "succeeded",
    "failed",
    "cancelled",
    "stopRequested",
    "aborted",
    "killed",
    "finished",
    "ignored",
)
