# -*- coding: utf-8 -*-
"""Shared guardrails for unstable external data-source calls."""

from __future__ import annotations

import math
import os
from queue import Empty, Queue
import threading
from typing import Any, Callable, TypeVar

T = TypeVar("T")

_DISABLE_TIMEOUT_TOKENS = {"0", "false", "off", "none", "disabled"}


def _is_bool_like(value: object) -> bool:
    return isinstance(value, bool) or type(value).__name__ in {"bool", "bool_"}


def _coerce_default_timeout(default: float) -> float | None:
    if _is_bool_like(default):
        raise ValueError("default timeout must be numeric, got bool")
    val = float(default)
    return val if math.isfinite(val) and val > 0 else None


class SourceCallTimeout(TimeoutError):
    """Raised when a source wrapper exceeds AlphaSift's caller-side timeout."""


def parse_source_timeout_seconds(
    specific_env: str,
    *,
    default: float,
    fallback_env: str = "ALPHASIFT_SOURCE_CALL_TIMEOUT_SEC",
) -> float | None:
    """Return a positive timeout, or ``None`` when timeout guarding is disabled."""
    eff_default = _coerce_default_timeout(default)
    raw = os.getenv(specific_env)
    if raw is None or not raw.strip():
        raw = os.getenv(fallback_env)
    if raw is None:
        return eff_default
    cleaned = raw.strip().lower()
    if not cleaned:
        return eff_default
    if cleaned in _DISABLE_TIMEOUT_TOKENS:
        return None
    try:
        timeout = float(cleaned)
    except ValueError:
        return eff_default
    if not math.isfinite(timeout):
        return eff_default
    return timeout if timeout > 0 else None


def call_with_timeout(
    func: Callable[..., T],
    *args: Any,
    timeout_sec: float | None,
    label: str,
    **kwargs: Any,
) -> T:
    """Run ``func`` with a bounded wait for the caller.

    Python cannot force-stop a thread that is already blocked inside a third-party
    library. The worker is daemonized so the caller can fall back promptly and a
    finished CLI process is not kept alive by a stuck wrapper call.
    """
    if timeout_sec is None:
        return func(*args, **kwargs)
    if _is_bool_like(timeout_sec):
        raise ValueError("timeout_sec must be a positive number or None, got bool")
    timeout = float(timeout_sec)
    if not math.isfinite(timeout) or timeout <= 0:
        return func(*args, **kwargs)

    result_queue: Queue[tuple[bool, object]] = Queue(maxsize=1)

    def run() -> None:
        try:
            result_queue.put((True, func(*args, **kwargs)))
        except BaseException as exc:  # noqa: BLE001 - propagate worker failures to caller.
            result_queue.put((False, exc))

    worker = threading.Thread(target=run, name=f"alphasift-source:{label}", daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise SourceCallTimeout(f"{label} timed out after {timeout:g}s")

    try:
        ok, payload = result_queue.get_nowait()
    except Empty as exc:
        raise RuntimeError(f"{label} exited without returning a result") from exc
    if ok:
        return payload  # type: ignore[return-value]
    raise payload
