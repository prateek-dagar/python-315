# Python 3.15 Deep Dive — Companion Code & Benchmarks

Runnable examples and benchmarks accompanying the **Python 3.15 Deep Dive** series.

## Requirements & Environments

- **Python 3.15.0+** (required for all Part 1 features).
- **Optional pre-3.15 comparison baseline** (e.g., Python 3.13.5) and `pandas`, `numpy`, `requests` for the cold-start CLI benchmark.

If you use `pyenv`, you can create matching virtual environments:

```bash
~/.pyenv/versions/3.13.5/bin/python -m venv .venv/3.13.5
~/.pyenv/versions/3.15.0/bin/python -m venv .venv/3.15.0
.venv/3.13.5/bin/pip install pandas numpy requests
.venv/3.15.0/bin/pip install pandas numpy requests
```

## Part 1: Syntax & Ergonomics

Directory: [`part1_syntax_ergonomics/`](part1_syntax_ergonomics)

| File | Topic | Run |
| --- | --- | --- |
| [`01_lazy_imports.py`](part1_syntax_ergonomics/01_lazy_imports.py) | Explicit `lazy import` (PEP 810), `LazyImportType`, scope rules & filters | `.venv/3.15.0/bin/python part1_syntax_ergonomics/01_lazy_imports.py` |
| [`02_pep798_unpacking_comprehensions.py`](part1_syntax_ergonomics/02_pep798_unpacking_comprehensions.py) | Unpacking `*` / `**` in comprehensions & async generators (PEP 798) | `.venv/3.15.0/bin/python part1_syntax_ergonomics/02_pep798_unpacking_comprehensions.py` |
| [`03_frozendict.py`](part1_syntax_ergonomics/03_frozendict.py) | Built-in `frozendict` (PEP 814) in `set()`, `MappingProxyType`, and `@lru_cache` | `.venv/3.15.0/bin/python part1_syntax_ergonomics/03_frozendict.py` |
| [`04_sentinel.py`](part1_syntax_ergonomics/04_sentinel.py) | Built-in `sentinel()` for optional args, `queue.Queue` poison pills & `pickle` | `.venv/3.15.0/bin/python part1_syntax_ergonomics/04_sentinel.py` |
| [`benchmark_part1.py`](part1_syntax_ergonomics/benchmark_part1.py) | Unified time & memory benchmarks comparing Python 3.13.5 vs. 3.15.0 | `.venv/3.15.0/bin/python part1_syntax_ergonomics/benchmark_part1.py` |
| [`baseline_benchmarks.py`](part1_syntax_ergonomics/baseline_benchmarks.py) | Shared pre-3.15 baseline functions reused by `benchmark_part1.py` | `.venv/3.13.5/bin/python part1_syntax_ergonomics/baseline_benchmarks.py` |
| [`tables/`](part1_syntax_ergonomics/tables) | Rendered 2x PNG benchmark tables for the Medium article | — |
