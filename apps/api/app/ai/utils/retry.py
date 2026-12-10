from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def run_with_retry(
    fn: Callable[[], T],
    attempts: int,
    retryable: tuple[type[Exception], ...],
    on_retry: Callable[[int, Exception], None] | None = None,
) -> T:
    """Bounded, deterministic retry for transient provider failures only.

    Structured-output validation errors are deliberately not retryable here;
    those are handled by the graph's bounded correction node.
    """
    if attempts < 1:
        raise ValueError("attempts must be >= 1")
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except retryable as exc:
            last_error = exc
            if on_retry is not None:
                on_retry(attempt, exc)
    assert last_error is not None
    raise last_error
