# src/brain_signal_hooks.py
"""Install and restore SIGTERM/SIGINT shutdown hooks that latch Brain shutdown."""
from __future__ import annotations

import signal
from typing import Any


def install(brain: Any) -> dict[int, Any]:
    """Chain SIGTERM/SIGINT handlers that call brain.mark_shutting_down()."""
    prev_handlers: dict[int, Any] = {}

    def _make_hook(prev: Any):
        def _hook(sig: int, frame: Any) -> None:
            brain.mark_shutting_down()
            if callable(prev):
                prev(sig, frame)
            elif prev == signal.SIG_DFL:
                signal.signal(sig, signal.SIG_DFL)
                signal.raise_signal(sig)
        return _hook

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            prev = signal.getsignal(sig)
            signal.signal(sig, _make_hook(prev))
            prev_handlers[sig] = prev
        except ValueError:
            pass
    return prev_handlers


def restore(prev: dict[int, Any]) -> None:
    """Restore previously registered signal handlers."""
    for sig, handler in prev.items():
        if handler is not None:
            try:
                signal.signal(sig, handler)
            except (ValueError, TypeError):
                pass
