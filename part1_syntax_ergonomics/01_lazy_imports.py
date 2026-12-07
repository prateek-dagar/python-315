"""Python 3.15 Deep Dive (Part 1) — Section 1: Explicit Lazy Imports (PEP 810).

Demonstrates:
1. Pre-3.15 workarounds (inline imports & importlib.util.LazyLoader)
2. Python 3.15 top-level `lazy import` and `lazy from ... import`
3. Under-the-hood proxy inspection in `globals()` (`types.LazyImportType`)
4. Scope restrictions (SyntaxError inside functions, classes, try/except)
5. Runtime controls (`sys.get_lazy_imports`, `sys.set_lazy_imports_filter`)

Run with Python 3.15+:
    python3.15 part1_syntax_ergonomics/01_lazy_imports.py
"""

from __future__ import annotations

import importlib.util
import sys
import types

# --- Python 3.15: Clean, explicit top-level lazy imports ---
# Neither module is loaded or added to sys.modules until first accessed.
lazy import json
lazy import statistics
lazy from xml.etree import ElementTree


def inspect_lazy_proxy() -> None:
    """Inspect globals() before and after accessing a lazy import."""
    print("=== 1. Proxy Inspection (globals() & sys.modules) ===")
    print("Before access:")
    print(f"  'json' in sys.modules: {'json' in sys.modules}")
    print(f"  type(globals()['json']): {type(globals()['json'])}")
    print(
        f"  isinstance(..., types.LazyImportType): "
        f"{isinstance(globals()['json'], types.LazyImportType)}"
    )

    # First attribute access triggers module loading and replaces the proxy.
    payload = json.dumps({"status": "ok", "python": "3.15"})

    print("After access (json.dumps):")
    print(f"  payload: {payload}")
    print(f"  'json' in sys.modules: {'json' in sys.modules}")
    print(f"  type(globals()['json']): {type(globals()['json'])}")


def cli_entrypoint(command: str, samples: list[float] | None = None) -> None:
    """Simulated CLI demonstrating deferred imports on --version / --help."""
    print("\n=== 2. Simulated CLI Cold Path vs Heavy Path ===")
    if command == "version":
        print("DataCLI v3.1.0")
        print(f"  'statistics' loaded? {'statistics' in sys.modules}")
        print(f"  'xml.etree.ElementTree' loaded? {'xml.etree.ElementTree' in sys.modules}")
        return

    if command == "analyze" and samples:
        mean_val = statistics.fmean(samples)
        stdev_val = statistics.stdev(samples)
        root = ElementTree.Element("summary", mean=f"{mean_val:.2f}", stdev=f"{stdev_val:.2f}")
        print(f"  Analysis XML: {ElementTree.tostring(root, encoding='unicode')}")
        print(f"  'statistics' loaded? {'statistics' in sys.modules}")


def pre_315_lazyloader_workaround() -> None:
    """Pre-3.15 workaround using importlib.util.LazyLoader."""
    print("\n=== 3. Pre-3.15 Workaround: importlib.util.LazyLoader ===")
    target = "html"
    sys.modules.pop(target, None)

    spec = importlib.util.find_spec(target)
    assert spec is not None and spec.loader is not None
    loader = importlib.util.LazyLoader(spec.loader)
    spec.loader = loader
    lazy_html = importlib.util.module_from_spec(spec)
    sys.modules[target] = lazy_html
    loader.exec_module(lazy_html)

    print(f"  Before use, type: {type(lazy_html)}")
    escaped = lazy_html.escape("<script>alert(1)</script>")
    print(f"  After use, escaped: {escaped}")


def demonstrate_scope_restrictions() -> None:
    """Verify that `lazy import` is rejected outside module top-level scope."""
    print("\n=== 4. Top-Level Scope Restriction ===")
    invalid_snippets = {
        "function": "def f():\n    lazy import math\n",
        "class": "class C:\n    lazy import math\n",
        "try_except": "try:\n    lazy import math\nexcept ImportError:\n    pass\n",
    }
    for context_name, code in invalid_snippets.items():
        try:
            compile(code, f"<{context_name}>", "exec")
        except SyntaxError as exc:
            print(f"  {context_name}: SyntaxError -> {exc.msg}")


def demonstrate_runtime_controls() -> None:
    """Show Python 3.15 lazy import mode & filter APIs."""
    print("\n=== 5. Runtime Controls (sys.*_lazy_imports*) ===")
    print(f"  Current mode (sys.get_lazy_imports()): {sys.get_lazy_imports()!r}")
    print(
        "  Tip: Use `python3.15 -X lazy_imports=all app.py` or "
        "`PYTHON_LAZY_IMPORTS=all` to make all top-level imports lazy."
    )

    def block_csv_from_being_lazy(
        importer: str | None,
        module_name: str,
        fromlist: tuple[str, ...] | None,
    ) -> bool:
        return module_name != "csv"

    sys.set_lazy_imports_filter(block_csv_from_being_lazy)
    try:
        ns: dict[str, object] = {}
        exec("lazy import csv\n", ns)
        print(f"  With filter blocking 'csv', type(csv) is: {type(ns['csv'])}")
    finally:
        sys.set_lazy_imports_filter(None)


if __name__ == "__main__":
    inspect_lazy_proxy()
    cli_entrypoint("version")
    cli_entrypoint("analyze", [12.4, 15.1, 14.8, 13.9, 16.2])
    pre_315_lazyloader_workaround()
    demonstrate_scope_restrictions()
    demonstrate_runtime_controls()
