"""`briefings` never imports pydantic_ai, qa_agent or dataset_selector (011 research.md R1,
Engineering Principle 1). Checked in a fresh interpreter, so other tests' imports don't
hide a leak."""

import pkgutil
import subprocess
import sys

import briefings

FORBIDDEN = ("pydantic_ai", "qa_agent", "dataset_selector")


def test_briefings_modules_import_no_framework() -> None:
    modules = [f"briefings.{m.name}" for m in pkgutil.iter_modules(briefings.__path__)]
    assert "briefings.schema" in modules
    code = (
        "import importlib, sys\n"
        f"for name in {modules!r}: importlib.import_module(name)\n"
        f"print(sorted(m for m in sys.modules if m.split('.')[0] in {FORBIDDEN!r}))\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "[]"
