"""Python 3.15 Deep Dive (Part 1) — Section 2: Unpacking in Comprehensions (PEP 798).

Demonstrates:
1. Pre-3.15 workarounds (nested loops, itertools.chain.from_iterable, dict update loop)
2. PEP 798 list, set, and dict comprehension unpacking (* and **)
3. PEP 798 async generator expression unpacking

Run with Python 3.15+:
    python3.15 part1_syntax_ergonomics/02_pep798_unpacking_comprehensions.py
"""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import AsyncIterator


def pre_315_workarounds(
    batches: list[list[int]],
    configs: list[dict[str, object]],
) -> None:
    """How flattening and dict merging were written prior to Python 3.15."""
    print("=== 1. Pre-3.15 Workarounds ===")
    flat_loop = [item for batch in batches for item in batch]
    flat_chain = list(itertools.chain.from_iterable(batches))

    merged: dict[str, object] = {}
    for cfg in configs:
        merged.update(cfg)

    print(f"  Nested loop: {flat_loop}")
    print(f"  itertools.chain: {flat_chain}")
    print(f"  Manual dict loop: {merged}")


def pep798_comprehensions(
    batches: list[list[int]],
    configs: list[dict[str, object]],
) -> None:
    """PEP 798 unpacking in list, set, and dictionary comprehensions."""
    print("\n=== 2. Python 3.15 (PEP 798) Comprehensions ===")
    flat = [*batch for batch in batches]
    unique_items = {*batch for batch in batches}
    merged = {**cfg for cfg in configs}

    print(f"  List unpacking [*batch ...]: {flat}")
    print(f"  Set unpacking {{*batch ...}}: {sorted(unique_items)}")
    print(f"  Dict unpacking {{**cfg ...}}: {merged}")


async def async_page_fetcher() -> AsyncIterator[list[dict[str, int]]]:
    """Simulate an async paginated API yielding batches of records."""
    pages = [
        [{"id": 1}, {"id": 2}],
        [{"id": 3}],
        [{"id": 4}, {"id": 5}],
    ]
    for page in pages:
        await asyncio.sleep(0)
        yield page


async def stream_records() -> AsyncIterator[dict[str, int]]:
    """Flatten async pages lazily using PEP 798 in an async generator expression."""
    async for record in (*page async for page in async_page_fetcher()):
        yield record


async def pep798_async_generator() -> None:
    """Verify async generator expression unpacking."""
    print("\n=== 3. PEP 798 Async Generator Expression ===")
    collected = [record async for record in stream_records()]
    print(f"  Streamed records: {collected}")


if __name__ == "__main__":
    sample_batches = [[10, 20, 30], [40, 50], [20, 60, 70]]
    sample_configs = [
        {"host": "0.0.0.0", "port": 8000},
        {"port": 9000, "workers": 4},
    ]
    pre_315_workarounds(sample_batches, sample_configs)
    pep798_comprehensions(sample_batches, sample_configs)
    asyncio.run(pep798_async_generator())
