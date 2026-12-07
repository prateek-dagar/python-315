"""Python 3.15 Deep Dive (Part 1) — Section 4: Built-in `sentinel`.

Demonstrates:
1. Pre-3.15 `_STOP = object()` pitfalls (ugly repr, broken pickle identity)
2. Python 3.15 `sentinel()` for optional parameters (`None` is valid)
3. Python 3.15 `sentinel()` as a `queue.Queue` poison pill (`STOP`)
4. Identity preservation across `pickle` and `copy`

Run with Python 3.15+:
    python3.15 part1_syntax_ergonomics/04_sentinel.py
"""

from __future__ import annotations

import copy
import inspect
import pickle
from queue import Queue
import threading

_LEGACY_STOP = object()
UNSET = sentinel("UNSET")
STOP = sentinel("STOP")


def update_timeout(seconds: int | None | object = UNSET) -> str:
    """Distinguish an omitted argument from an explicit None."""
    if seconds is UNSET:
        return "Keeping existing timeout"
    return f"Setting timeout to {seconds}"


def demonstrate_queue_poison_pill() -> None:
    """Use `STOP = sentinel('STOP')` so `None` stays a valid queue payload."""
    print("\n=== 2. Queue Shutdown Signal (Poison Pill) ===")
    q: Queue[object] = Queue()
    processed: list[object] = []

    def worker() -> None:
        while True:
            item = q.get()
            if item is STOP:
                q.task_done()
                break
            processed.append(item)
            q.task_done()

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    q.put(None)  # Valid payload — must NOT stop the worker
    q.put({"job": "sync"})
    q.put(STOP)  # Clean, self-documenting stop flag
    q.join()
    t.join()

    print(f"  Processed items before STOP: {processed}")


def compare_sentinels() -> None:
    """Compare repr(), function signatures, copy, and pickle identity."""
    print("=== 1. Repr, Signature & Pickle Identity ===")
    print(f"  Legacy object() repr: {repr(_LEGACY_STOP)}")
    print(f"  Built-in STOP repr:   {repr(STOP)}")
    print(f"  update_timeout sig:   {inspect.signature(update_timeout)}")
    print(f"  update_timeout()      -> {update_timeout()}")
    print(f"  update_timeout(None)  -> {update_timeout(None)}")

    assert pickle.loads(pickle.dumps(_LEGACY_STOP)) is not _LEGACY_STOP
    assert pickle.loads(pickle.dumps(STOP)) is STOP
    assert copy.copy(STOP) is STOP
    assert copy.deepcopy(STOP) is STOP
    print("  Legacy object() survives pickle? False")
    print("  Built-in sentinel survives pickle? True")


if __name__ == "__main__":
    compare_sentinels()
    demonstrate_queue_poison_pill()
