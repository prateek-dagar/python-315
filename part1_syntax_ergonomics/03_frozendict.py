"""Python 3.15 Deep Dive (Part 1) — Section 3: Built-in `frozendict` (PEP 814).

Demonstrates:
1. Pre-3.15 `tuple(sorted(d.items()))` workaround for set deduplication and @lru_cache
2. Why `types.MappingProxyType` is unhashable and leaks backing dict mutations
3. Python 3.15 built-in `frozendict` in `set()`, dict keys, and `@lru_cache`

Run with Python 3.15+:
    python3.15 part1_syntax_ergonomics/03_frozendict.py
"""

from __future__ import annotations

from functools import lru_cache
from types import MappingProxyType


def pre_315_workarounds() -> None:
    """Show pre-3.15 set deduplication, cache workaround, and MappingProxyType."""
    print("=== 1. Pre-3.15 Workarounds ===")
    records = [{"id": 1, "role": "admin"}, {"id": 1, "role": "admin"}]
    unique_records = {tuple(sorted(r.items())) for r in records}
    print(f"  Deduplicated via tuple(sorted(...)): {unique_records}")

    raw = {"region": "ap-south-1", "tier": "pro"}
    proxy = MappingProxyType(raw)
    try:
        hash(proxy)
    except TypeError as exc:
        print(f"  hash(MappingProxyType) failed: {exc}")

    @lru_cache(maxsize=128)
    def fetch_plan_legacy(filters_tuple: tuple[tuple[str, str], ...]) -> float:
        filters = dict(filters_tuple)
        return 99.0 if filters.get("tier") == "pro" else 29.0

    price = fetch_plan_legacy(tuple(sorted(raw.items())))
    print(f"  Legacy @lru_cache result: {price}")


@lru_cache(maxsize=128)
def fetch_plan(filters: frozendict[str, str]) -> float:
    """Directly cache a function taking a frozendict argument."""
    return 99.0 if filters.get("tier") == "pro" else 29.0


def python315_frozendict() -> None:
    """Demonstrate built-in frozendict in set(), dict keys, and @lru_cache."""
    print("\n=== 2. Python 3.15 Built-in `frozendict` ===")
    records = [
        frozendict(id=1, role="admin"),
        frozendict(id=1, role="admin"),
        frozendict(id=2, role="viewer"),
    ]
    unique_records = set(records)
    print(f"  set(records): {unique_records}")

    query = frozendict(region="ap-south-1", tier="pro")
    print(f"  hash(query): {hash(query)}")
    print(f"  fetch_plan(query): {fetch_plan(query)} | {fetch_plan.cache_info()}")

    try:
        query["tier"] = "free"  # type: ignore[index]
    except TypeError as exc:
        print(f"  Mutation blocked: {exc}")


if __name__ == "__main__":
    pre_315_workarounds()
    python315_frozendict()
