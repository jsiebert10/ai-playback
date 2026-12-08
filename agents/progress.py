"""Progress events from a running agent, without changing its signature.

The agent calls report(...) wherever it wants to say what it is doing. The caller decides who
listens with `with reporting(callback):`. Outside that block report() does nothing, so the
agents work the same in tests, the eval and the app.

A ContextVar keeps concurrent requests apart: each fix reports to its own callback, and
asyncio tasks and asyncio.to_thread carry it along.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_listener: ContextVar[Callable[[dict], None] | None] = ContextVar("progress", default=None)


def report(**event) -> None:
    listener = _listener.get()
    if listener is not None:
        listener(event)


@contextmanager
def reporting(callback: Callable[[dict], None]) -> Iterator[None]:
    token = _listener.set(callback)
    try:
        yield
    finally:
        _listener.reset(token)
