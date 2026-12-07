"""Unified Benchmarks for Python 3.15 Deep Dive (Part 1).

Measures exact time and memory numbers on your local Python 3.15 runtime
and (optionally) compares against a pre-3.15 baseline interpreter (e.g. 3.13.5):

1. Lazy Imports (PEP 810): `my_app --help` cold start (pandas, numpy, requests)
2. Unpacking in Comprehensions (PEP 798): Flatten 10,000 lists (1,000,000 ints)
3. Built-in `frozendict` (PEP 814): 100,000 @lru_cache lookups & set deduplications
4. Built-in `sentinel`: `repr()`, pickle round-trip identity & throughput

Usage:
    .venv/3.15.0/bin/python part1_syntax_ergonomics/benchmark_part1.py
    .venv/3.15.0/bin/python part1_syntax_ergonomics/benchmark_part1.py --baseline-python .venv/3.13.5/bin/python
"""

from __future__ import annotations

import argparse
from functools import lru_cache
import importlib.util
import json
import pickle
import platform
import statistics
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path
from typing import Any

# Support both `python part1_syntax_ergonomics/benchmark_part1.py` and `-m` invocation.
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from baseline_benchmarks import (  # noqa: E402
    make_frozendict_baselines,
    make_pep798_baselines,
    measure_callable,
    run_legacy_sentinel,
)

BASELINE_SCRIPT = SCRIPT_DIR / "baseline_benchmarks.py"

DEFAULT_STDLIB_HEAVY_MODULES = [
    "asyncio",
    "decimal",
    "email.parser",
    "http.client",
    "inspect",
    "logging",
    "multiprocessing",
    "pydoc",
    "sqlite3",
    "tarfile",
    "unittest",
    "urllib.request",
    "xml.etree.ElementTree",
    "zipfile",
]
THIRD_PARTY_MODULES = ["pandas", "numpy", "requests"]


def _measure_cli_script(python_exe: str, script_text: str, runs: int) -> tuple[float, float]:
    """Run a CLI cold-start script in fresh subprocesses and return median ms and RSS MB."""
    times_ms: list[float] = []
    rss_mb_samples: list[float] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        script_path = Path(tmpdir) / "cli_bench.py"
        script_path.write_text(script_text, encoding="utf-8")

        # Warm OS filesystem cache once before timed runs.
        subprocess.run(
            [python_exe, str(script_path), "--help"],
            check=True,
            capture_output=True,
            text=True,
        )

        for _ in range(runs):
            start = time.perf_counter()
            proc = subprocess.run(
                [python_exe, str(script_path), "--help"],
                check=True,
                capture_output=True,
                text=True,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000.0
            times_ms.append(elapsed_ms)
            rss_mb_samples.append(float(proc.stdout.strip().splitlines()[-1]))

    return statistics.median(times_ms), statistics.median(rss_mb_samples)


def _run_baseline_suite(
    baseline_python: str,
    runs: int,
    calls: int,
    iterations: int,
) -> dict[str, Any]:
    """Run `baseline_benchmarks.py` in the baseline Python interpreter."""
    out = subprocess.check_output(
        [
            baseline_python,
            str(BASELINE_SCRIPT),
            "--runs",
            str(runs),
            "--calls",
            str(calls),
            "--iterations",
            str(iterations),
        ],
        text=True,
    )
    return json.loads(out)


def benchmark_lazy_imports(runs: int, baseline_python: str | None) -> None:
    """Benchmark Section 1: `my_app --help` cold start."""
    has_third_party = all(importlib.util.find_spec(m) is not None for m in THIRD_PARTY_MODULES)
    modules = THIRD_PARTY_MODULES if has_third_party else DEFAULT_STDLIB_HEAVY_MODULES
    label = ", ".join(modules) if has_third_party else f"{len(modules)} heavy stdlib modules"

    eager_imports = "\n".join(f"import {m}" for m in modules)
    lazy_imports = "\n".join(f"lazy import {m}" for m in modules)
    inline_imports = "\n".join(f"    import {m}" for m in modules)

    rss_helper = textwrap.dedent(
        """
        import resource, sys
        def print_rss_mb():
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            mb = rss / (1024 * 1024) if sys.platform == "darwin" else rss / 1024
            print(f"{mb:.4f}")
        """
    )

    eager_script = f"{eager_imports}\n{rss_helper}\nif '--help' in sys.argv:\n    print_rss_mb()\n"
    inline_script = (
        f"{rss_helper}\ndef run_work():\n{inline_imports}\nif '--help' in sys.argv:\n    print_rss_mb()\n"
    )
    lazy_script = f"{lazy_imports}\n{rss_helper}\nif '--help' in sys.argv:\n    print_rss_mb()\n"

    rows: list[tuple[str, float, float]] = []
    if baseline_python:
        b_ver = subprocess.check_output(
            [baseline_python, "-c", "import platform; print(platform.python_version())"],
            text=True,
        ).strip()
        b_eager_ms, b_eager_mb = _measure_cli_script(baseline_python, eager_script, runs)
        b_inline_ms, b_inline_mb = _measure_cli_script(baseline_python, inline_script, runs)
        rows.append((f"Eager Imports (Python {b_ver})", b_eager_ms, b_eager_mb))
        rows.append((f"Inline Function Imports (Python {b_ver})", b_inline_ms, b_inline_mb))

    p315_ver = platform.python_version()
    eager_ms, eager_mb = _measure_cli_script(sys.executable, eager_script, runs)
    inline_ms, inline_mb = _measure_cli_script(sys.executable, inline_script, runs)
    lazy_ms, lazy_mb = _measure_cli_script(sys.executable, lazy_script, runs)
    rows.append((f"Eager Imports (Python {p315_ver})", eager_ms, eager_mb))
    rows.append((f"Inline Function Imports (Python {p315_ver})", inline_ms, inline_mb))
    rows.append((f"Python {p315_ver} `lazy import`", lazy_ms, lazy_mb))

    print(f"\n### 1. Lazy Imports — `my_app --help` Cold Start ({label}, median of {runs} runs)")
    print("| Approach | Startup Time | Peak Memory (RSS) |")
    print("| --- | ---: | ---: |")
    for name, ms, mb in rows:
        print(f"| {name} | {ms:.1f} ms | {mb:.1f} MB |")


def benchmark_pep798(runs: int, baseline_data: dict[str, Any] | None) -> None:
    """Benchmark Section 2: Flattening 10,000 lists (1,000,000 total integers)."""
    batches = [list(range(100)) for _ in range(10_000)]
    nested_comp, itertools_chain = make_pep798_baselines(batches)

    def pep798_unpack() -> list[int]:
        return [*sub for sub in batches]

    rows: list[tuple[str, float, float]] = []
    if baseline_data:
        b_ver = baseline_data["ver"]
        b_pep = baseline_data["pep798"]
        rows.append((f"Nested Loop (Python {b_ver})", b_pep["nested"][0], b_pep["nested"][1]))
        rows.append((f"`itertools.chain.from_iterable()` (Python {b_ver})", b_pep["chain"][0], b_pep["chain"][1]))

    p315_ver = platform.python_version()
    nested_ms, nested_b = measure_callable(nested_comp, runs)
    chain_ms, chain_b = measure_callable(itertools_chain, runs)
    unpack_ms, unpack_b = measure_callable(pep798_unpack, runs)
    rows.append((f"Nested Loop (Python {p315_ver})", nested_ms, nested_b))
    rows.append((f"`itertools.chain.from_iterable()` (Python {p315_ver})", chain_ms, chain_b))
    rows.append((f"Python {p315_ver} `[*sub for sub in L]`", unpack_ms, unpack_b))

    print(f"\n### 2. PEP 798 Unpacking — Flatten 10,000 Lists (1,000,000 ints, median of {runs} runs)")
    print("| Approach | Execution Time | Peak Traced Memory |")
    print("| --- | ---: | ---: |")
    for name, ms, mem_b in rows:
        print(f"| {name} | {ms:.2f} ms | {mem_b / (1024 * 1024):.2f} MB |")


def benchmark_frozendict(
    runs: int,
    calls: int,
    baseline_data: dict[str, Any] | None,
) -> None:
    """Benchmark Section 3: 100,000 @lru_cache lookups & set deduplications."""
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

    frozen_queries = [frozendict(q) for q in raw_queries]
    frozen_records = [frozendict(r) for r in raw_records]

    @lru_cache(maxsize=128)
    def frozendict_cached(filters: frozendict[str, str]) -> float:
        return 99.0 if filters.get("tier") == "pro" else 29.0

    def run_frozendict_cache() -> float:
        frozendict_cached.cache_clear()
        total = 0.0
        n = len(frozen_queries)
        for i in range(calls):
            total += frozendict_cached(frozen_queries[i % n])
        return total

    def run_frozendict_set_dedup() -> int:
        return len(set(frozen_records))

    cache_rows: list[tuple[str, float, float]] = []
    dedup_rows: list[tuple[str, float, float]] = []

    if baseline_data:
        b_ver = baseline_data["ver"]
        b_fd = baseline_data["frozendict"]
        cache_rows.append((f"Pre-3.15 `tuple(sorted(d.items()))` (Python {b_ver})", b_fd["cache"][0], b_fd["cache"][1]))
        dedup_rows.append((f"Pre-3.15 `{{tuple(sorted(r.items())) ...}}` (Python {b_ver})", b_fd["dedup"][0], b_fd["dedup"][1]))

    p315_ver = platform.python_version()
    leg_c_ms, leg_c_b = measure_callable(run_legacy_cache, runs)
    fd_c_ms, fd_c_b = measure_callable(run_frozendict_cache, runs)
    cache_rows.append((f"`tuple(sorted(d.items()))` (Python {p315_ver})", leg_c_ms, leg_c_b))
    cache_rows.append((f"Python {p315_ver} `frozendict`", fd_c_ms, fd_c_b))

    leg_d_ms, leg_d_b = measure_callable(run_legacy_set_dedup, runs)
    fd_d_ms, fd_d_b = measure_callable(run_frozendict_set_dedup, runs)
    dedup_rows.append((f"`{{tuple(sorted(r.items())) ...}}` (Python {p315_ver})", leg_d_ms, leg_d_b))
    dedup_rows.append((f"Python {p315_ver} `set(frozendict_records)`", fd_d_ms, fd_d_b))

    print(f"\n### 3a. `frozendict` — {calls:,} `@lru_cache` Lookups (median of {runs} runs)")
    print("| Approach | Total Time | Peak Traced Memory |")
    print("| --- | ---: | ---: |")
    for name, ms, mem_b in cache_rows:
        print(f"| {name} | {ms:.2f} ms | {mem_b / 1024:.2f} KB |")

    print(f"\n### 3b. `frozendict` — {calls:,} Record `set()` Deduplication (median of {runs} runs)")
    print("| Approach | Total Time | Peak Traced Memory |")
    print("| --- | ---: | ---: |")
    for name, ms, mem_b in dedup_rows:
        print(f"| {name} | {ms:.2f} ms | {mem_b / 1024:.2f} KB |")


BENCH_STOP = sentinel("BENCH_STOP")


def benchmark_sentinel(iterations: int, baseline_data: dict[str, Any] | None) -> None:
    """Verify & time Section 4: object() vs built-in sentinel pickle round-trips."""
    rows: list[tuple[str, str, bool, float]] = []

    if baseline_data:
        b_ver = baseline_data["ver"]
        b_sen = baseline_data["sentinel"]
        rows.append((f"Pre-3.15 `object()` (Python {b_ver})", b_sen["repr"], b_sen["ok"], b_sen["ms"]))

    leg = run_legacy_sentinel(iterations)

    t1 = time.perf_counter()
    for _ in range(iterations):
        _ = pickle.loads(pickle.dumps(BENCH_STOP)) is BENCH_STOP
    sen_ms = (time.perf_counter() - t1) * 1000.0
    sen_ok = pickle.loads(pickle.dumps(BENCH_STOP)) is BENCH_STOP

    p315_ver = platform.python_version()
    rows.append((f"`object()` (Python {p315_ver})", leg["repr"], leg["ok"], leg["ms"]))
    rows.append((f"Python {p315_ver} `sentinel()`", repr(BENCH_STOP), sen_ok, sen_ms))

    print(f"\n### 4. `sentinel` — Pickle Identity & Round-Trip ({iterations:,} iterations)")
    print("| Implementation | `repr()` | Identity Survives `pickle`? | Time |")
    print("| --- | --- | --- | ---: |")
    for name, r, ok, ms in rows:
        print(f"| {name} | `{r}` | {ok} | {ms:.2f} ms |")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Part 1 Python 3.15 benchmarks.")
    parser.add_argument("--runs", type=int, default=5, help="Timed runs per benchmark (default: 5)")
    parser.add_argument(
        "--baseline-python",
        type=str,
        default=None,
        help="Optional path to pre-3.15 Python executable (e.g. .venv/3.13.5/bin/python)",
    )
    args = parser.parse_args()

    baseline = args.baseline_python
    if baseline is None:
        candidate = Path(".venv/3.13.5/bin/python")
        if candidate.exists():
            baseline = str(candidate)

    calls = 100_000
    iterations = 50_000
    baseline_data = _run_baseline_suite(baseline, args.runs, calls, iterations) if baseline else None

    print(
        f"Target: Python {platform.python_version()} ({sys.executable})\n"
        f"Baseline: {baseline or 'none (single-version mode)'} | "
        f"Platform: {platform.system()} {platform.machine()}"
    )
    benchmark_lazy_imports(runs=max(args.runs, 5), baseline_python=baseline)
    benchmark_pep798(runs=args.runs, baseline_data=baseline_data)
    benchmark_frozendict(runs=args.runs, calls=calls, baseline_data=baseline_data)
    benchmark_sentinel(iterations=iterations, baseline_data=baseline_data)


if __name__ == "__main__":
    main()
