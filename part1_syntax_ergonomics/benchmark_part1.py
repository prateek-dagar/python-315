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
import itertools
import json
import pickle
import platform
import statistics
import subprocess
import sys
import tempfile
import textwrap
import time
import tracemalloc
from pathlib import Path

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

    rows: list[tuple[str, str, float, float]] = []
    if baseline_python:
        b_ver = subprocess.check_output([baseline_python, "-c", "import platform; print(platform.python_version())"], text=True).strip()
        b_eager_ms, b_eager_mb = _measure_cli_script(baseline_python, eager_script, runs)
        b_inline_ms, b_inline_mb = _measure_cli_script(baseline_python, inline_script, runs)
        rows.append((f"Eager Imports (Python {b_ver})", b_ver, b_eager_ms, b_eager_mb))
        rows.append((f"Inline Function Imports (Python {b_ver})", b_ver, b_inline_ms, b_inline_mb))

    p315_ver = platform.python_version()
    eager_ms, eager_mb = _measure_cli_script(sys.executable, eager_script, runs)
    inline_ms, inline_mb = _measure_cli_script(sys.executable, inline_script, runs)
    lazy_ms, lazy_mb = _measure_cli_script(sys.executable, lazy_script, runs)
    rows.append((f"Eager Imports (Python {p315_ver})", p315_ver, eager_ms, eager_mb))
    rows.append((f"Inline Function Imports (Python {p315_ver})", p315_ver, inline_ms, inline_mb))
    rows.append((f"Python {p315_ver} `lazy import`", p315_ver, lazy_ms, lazy_mb))

    print(f"\n### 1. Lazy Imports — `my_app --help` Cold Start ({label}, median of {runs} runs)")
    print("| Approach | Startup Time | Peak Memory (RSS) |")
    print("| --- | ---: | ---: |")
    for name, _, ms, mb in rows:
        print(f"| {name} | {ms:.1f} ms | {mb:.1f} MB |")


def _measure_callable(fn, runs: int) -> tuple[float, float]:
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


def _run_remote_snippet(python_exe: str, code: str) -> dict[str, object]:
    """Execute a benchmark helper snippet in a target Python interpreter and parse JSON."""
    out = subprocess.check_output([python_exe, "-c", code], text=True)
    return json.loads(out)


def benchmark_pep798(runs: int, baseline_python: str | None) -> None:
    """Benchmark Section 2: Flattening 10,000 lists (1,000,000 total integers)."""
    batches = [list(range(100)) for _ in range(10_000)]

    def nested_comp() -> list[int]:
        return [x for sub in batches for x in sub]

    def itertools_chain() -> list[int]:
        return list(itertools.chain.from_iterable(batches))

    def pep798_unpack() -> list[int]:
        return [*sub for sub in batches]

    rows: list[tuple[str, float, float]] = []
    if baseline_python:
        code = textwrap.dedent(
            f"""
            import itertools, json, platform, statistics, time, tracemalloc
            batches = [list(range(100)) for _ in range(10_000)]
            def measure(fn):
                fn()
                ts, mems = [], []
                for _ in range({runs}):
                    tracemalloc.start()
                    t0 = time.perf_counter()
                    fn()
                    ts.append((time.perf_counter() - t0) * 1000.0)
                    _, peak = tracemalloc.get_traced_memory()
                    tracemalloc.stop()
                    mems.append(peak)
                return statistics.median(ts), statistics.median(mems)
            n_ms, n_b = measure(lambda: [x for sub in batches for x in sub])
            c_ms, c_b = measure(lambda: list(itertools.chain.from_iterable(batches)))
            print(json.dumps({{"ver": platform.python_version(), "nested": [n_ms, n_b], "chain": [c_ms, c_b]}}))
            """
        )
        b = _run_remote_snippet(baseline_python, code)
        b_ver = b["ver"]
        rows.append((f"Nested Loop (Python {b_ver})", b["nested"][0], b["nested"][1]))
        rows.append((f"`itertools.chain.from_iterable()` (Python {b_ver})", b["chain"][0], b["chain"][1]))

    p315_ver = platform.python_version()
    nested_ms, nested_b = _measure_callable(nested_comp, runs)
    chain_ms, chain_b = _measure_callable(itertools_chain, runs)
    unpack_ms, unpack_b = _measure_callable(pep798_unpack, runs)
    rows.append((f"Nested Loop (Python {p315_ver})", nested_ms, nested_b))
    rows.append((f"`itertools.chain.from_iterable()` (Python {p315_ver})", chain_ms, chain_b))
    rows.append((f"Python {p315_ver} `[*sub for sub in L]`", unpack_ms, unpack_b))

    print(f"\n### 2. PEP 798 Unpacking — Flatten 10,000 Lists (1,000,000 ints, median of {runs} runs)")
    print("| Approach | Execution Time | Peak Traced Memory |")
    print("| --- | ---: | ---: |")
    for name, ms, mem_b in rows:
        print(f"| {name} | {ms:.2f} ms | {mem_b / (1024 * 1024):.2f} MB |")


def benchmark_frozendict(runs: int, calls: int, baseline_python: str | None) -> None:
    """Benchmark Section 3: 100,000 @lru_cache lookups & set deduplications."""
    raw_queries = [
        {"region": f"region-{i % 16}", "tier": "pro" if i % 2 == 0 else "basic"}
        for i in range(64)
    ]
    raw_records = [{"id": i % 64, "role": "admin" if i % 2 == 0 else "viewer"} for i in range(calls)]
    frozen_queries = [frozendict(q) for q in raw_queries]
    frozen_records = [frozendict(r) for r in raw_records]

    @lru_cache(maxsize=128)
    def legacy_cached(filters_tuple: tuple[tuple[str, str], ...]) -> float:
        return 99.0 if dict(filters_tuple).get("tier") == "pro" else 29.0

    @lru_cache(maxsize=128)
    def frozendict_cached(filters: frozendict[str, str]) -> float:
        return 99.0 if filters.get("tier") == "pro" else 29.0

    def run_legacy_cache() -> float:
        legacy_cached.cache_clear()
        total = 0.0
        n = len(raw_queries)
        for i in range(calls):
            total += legacy_cached(tuple(sorted(raw_queries[i % n].items())))
        return total

    def run_frozendict_cache() -> float:
        frozendict_cached.cache_clear()
        total = 0.0
        n = len(frozen_queries)
        for i in range(calls):
            total += frozendict_cached(frozen_queries[i % n])
        return total

    def run_legacy_set_dedup() -> int:
        return len({tuple(sorted(r.items())) for r in raw_records})

    def run_frozendict_set_dedup() -> int:
        return len(set(frozen_records))

    cache_rows: list[tuple[str, float, float]] = []
    dedup_rows: list[tuple[str, float, float]] = []

    if baseline_python:
        code = textwrap.dedent(
            f"""
            from functools import lru_cache
            import json, platform, statistics, time, tracemalloc
            calls = {calls}
            raw_queries = [{{"region": f"region-{{i % 16}}", "tier": "pro" if i % 2 == 0 else "basic"}} for i in range(64)]
            raw_records = [{{"id": i % 64, "role": "admin" if i % 2 == 0 else "viewer"}} for i in range(calls)]
            @lru_cache(maxsize=128)
            def legacy_cached(ft):
                return 99.0 if dict(ft).get("tier") == "pro" else 29.0
            def run_cache():
                legacy_cached.cache_clear()
                total = 0.0
                for i in range(calls):
                    total += legacy_cached(tuple(sorted(raw_queries[i % 64].items())))
                return total
            def run_dedup():
                return len({{tuple(sorted(r.items())) for r in raw_records}})
            def measure(fn):
                fn()
                ts, mems = [], []
                for _ in range({runs}):
                    tracemalloc.start()
                    t0 = time.perf_counter()
                    fn()
                    ts.append((time.perf_counter() - t0) * 1000.0)
                    _, peak = tracemalloc.get_traced_memory()
                    tracemalloc.stop()
                    mems.append(peak)
                return statistics.median(ts), statistics.median(mems)
            c_ms, c_b = measure(run_cache)
            d_ms, d_b = measure(run_dedup)
            print(json.dumps({{"ver": platform.python_version(), "cache": [c_ms, c_b], "dedup": [d_ms, d_b]}}))
            """
        )
        b = _run_remote_snippet(baseline_python, code)
        b_ver = b["ver"]
        cache_rows.append((f"Pre-3.15 `tuple(sorted(d.items()))` (Python {b_ver})", b["cache"][0], b["cache"][1]))
        dedup_rows.append((f"Pre-3.15 `{{tuple(sorted(r.items())) ...}}` (Python {b_ver})", b["dedup"][0], b["dedup"][1]))

    p315_ver = platform.python_version()
    leg_c_ms, leg_c_b = _measure_callable(run_legacy_cache, runs)
    fd_c_ms, fd_c_b = _measure_callable(run_frozendict_cache, runs)
    cache_rows.append((f"`tuple(sorted(d.items()))` (Python {p315_ver})", leg_c_ms, leg_c_b))
    cache_rows.append((f"Python {p315_ver} `frozendict`", fd_c_ms, fd_c_b))

    leg_d_ms, leg_d_b = _measure_callable(run_legacy_set_dedup, runs)
    fd_d_ms, fd_d_b = _measure_callable(run_frozendict_set_dedup, runs)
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


_BENCH_LEGACY_STOP = object()
BENCH_STOP = sentinel("BENCH_STOP")


def benchmark_sentinel(iterations: int = 50_000, baseline_python: str | None = None) -> None:
    """Verify & time Section 4: object() vs built-in sentinel pickle round-trips."""
    rows: list[tuple[str, str, bool, float]] = []

    if baseline_python:
        code = textwrap.dedent(
            f"""
            import json, pickle, platform, time
            STOP = object()
            t0 = time.perf_counter()
            for _ in range({iterations}):
                _ = pickle.loads(pickle.dumps(STOP)) is STOP
            ms = (time.perf_counter() - t0) * 1000.0
            ok = pickle.loads(pickle.dumps(STOP)) is STOP
            print(json.dumps({{"ver": platform.python_version(), "repr": repr(STOP), "ok": ok, "ms": ms}}))
            """
        )
        b = _run_remote_snippet(baseline_python, code)
        rows.append((f"Pre-3.15 `object()` (Python {b['ver']})", b["repr"], b["ok"], b["ms"]))

    t0 = time.perf_counter()
    for _ in range(iterations):
        _ = pickle.loads(pickle.dumps(_BENCH_LEGACY_STOP)) is _BENCH_LEGACY_STOP
    leg_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    for _ in range(iterations):
        _ = pickle.loads(pickle.dumps(BENCH_STOP)) is BENCH_STOP
    sen_ms = (time.perf_counter() - t1) * 1000.0

    p315_ver = platform.python_version()
    rows.append((f"`object()` (Python {p315_ver})", repr(_BENCH_LEGACY_STOP), pickle.loads(pickle.dumps(_BENCH_LEGACY_STOP)) is _BENCH_LEGACY_STOP, leg_ms))
    rows.append((f"Python {p315_ver} `sentinel()`", repr(BENCH_STOP), pickle.loads(pickle.dumps(BENCH_STOP)) is BENCH_STOP, sen_ms))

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

    print(
        f"Target: Python {platform.python_version()} ({sys.executable})\n"
        f"Baseline: {baseline or 'none (single-version mode)'} | "
        f"Platform: {platform.system()} {platform.machine()}"
    )
    benchmark_lazy_imports(runs=max(args.runs, 5), baseline_python=baseline)
    benchmark_pep798(runs=args.runs, baseline_python=baseline)
    benchmark_frozendict(runs=args.runs, calls=100_000, baseline_python=baseline)
    benchmark_sentinel(baseline_python=baseline)


if __name__ == "__main__":
    main()
