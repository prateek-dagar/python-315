"""Pre-3.15 baseline benchmark functions (compatible with Python 3.10+ and 3.15+).

Reused directly by `benchmark_part1.py` in Python 3.15 and executed as a
standalone JSON worker when comparing against a baseline interpreter (e.g. 3.13.5).
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from functools import lru_cache
import itertools
import json
import pickle
import platform
import statistics
import time
import tracemalloc
from typing import Any

_LEGACY_STOP = object()


def measure_callable(fn: Callable[[], Any], runs: int) -> tuple[float, float]:
    """Measure median execution time (ms) and peak traced memory (bytes)."""
    fn()  # warmup
    times_ms: list[float] = []
    peak_bytes_list: list[int] = []

    for _ in range(runs):
        tracemalloc.start()
        start = time.perf_counter()
        _ = fn()
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        times_ms.append(elapsed_ms)
        peak_bytes_list.append(peak_bytes)

    return statistics.median(times_ms), float(statistics.median(peak_bytes_list))


def make_pep798_baselines(
    batches: list[list[int]],
) -> tuple[Callable[[], list[int]], Callable[[], list[int]]]:
    """Return (nested_comp, itertools_chain) callables over `batches`."""

    def nested_comp() -> list[int]:
        return [x for sub in batches for x in sub]

    def itertools_chain() -> list[int]:
        return list(itertools.chain.from_iterable(batches))

    return nested_comp, itertools_chain


def make_frozendict_baselines(
    raw_queries: list[dict[str, str]],
    raw_records: list[dict[str, int | str]],
    calls: int,
) -> tuple[Callable[[], float], Callable[[], int]]:
    """Return (run_legacy_cache, run_legacy_set_dedup) callables."""

    @lru_cache(maxsize=128)
    def legacy_cached(filters_tuple: tuple[tuple[str, str], ...]) -> float:
        return 99.0 if dict(filters_tuple).get("tier") == "pro" else 29.0

    def run_legacy_cache() -> float:
        legacy_cached.cache_clear()
        total = 0.0
        n = len(raw_queries)
        for i in range(calls):
            total += legacy_cached(tuple(sorted(raw_queries[i % n].items())))
        return total

    def run_legacy_set_dedup() -> int:
        return len({tuple(sorted(r.items())) for r in raw_records})

    return run_legacy_cache, run_legacy_set_dedup


def run_legacy_sentinel(iterations: int) -> dict[str, Any]:
    """Measure object() pickle round-trips and identity preservation."""
    start = time.perf_counter()
    for _ in range(iterations):
        _ = pickle.loads(pickle.dumps(_LEGACY_STOP)) is _LEGACY_STOP
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    survives = pickle.loads(pickle.dumps(_LEGACY_STOP)) is _LEGACY_STOP
    return {"repr": repr(_LEGACY_STOP), "ok": survives, "ms": elapsed_ms}


def run_all(runs: int, calls: int, iterations: int) -> dict[str, Any]:
    """Run all pre-3.15 baseline benchmarks and return structured metrics."""
    batches = [list(range(100)) for _ in range(10_000)]
    nested_comp, itertools_chain = make_pep798_baselines(batches)

    raw_queries = [
        {"region": f"region-{i % 16}", "tier": "pro" if i % 2 == 0 else "basic"}
        for i in range(64)
    ]
    raw_records: list[dict[str, int | str]] = [
        {"id": i % 64, "role": "admin" if i % 2 == 0 else "viewer"}
        for i in range(calls)
    ]
    run_legacy_cache, run_legacy_set_dedup = make_frozendict_baselines(
        raw_queries, raw_records, calls
    )

    return {
        "ver": platform.python_version(),
        "pep798": {
            "nested": list(measure_callable(nested_comp, runs)),
            "chain": list(measure_callable(itertools_chain, runs)),
        },
        "frozendict": {
            "cache": list(measure_callable(run_legacy_cache, runs)),
            "dedup": list(measure_callable(run_legacy_set_dedup, runs)),
        },
        "sentinel": run_legacy_sentinel(iterations),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run pre-3.15 baseline benchmarks as JSON.")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--calls", type=int, default=100_000)
    parser.add_argument("--iterations", type=int, default=50_000)
    args = parser.parse_args()
    print(json.dumps(run_all(args.runs, args.calls, args.iterations)))


if __name__ == "__main__":
    main()
