"""The core/shell split is the load-bearing decision in this design, so it is
enforced by a test rather than by discipline."""

import ast
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parent.parent / "dxball" / "core"
FORBIDDEN = {"pygame", "numpy"}


def core_modules():
    return sorted(CORE.glob("*.py"))


def test_core_directory_is_not_empty():
    assert core_modules()


@pytest.mark.parametrize("path", core_modules(), ids=lambda p: p.name)
def test_core_module_imports_no_display_or_array_library(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert not (imported & FORBIDDEN), (
        f"{path.name} imports {sorted(imported & FORBIDDEN)}; the core must "
        f"stay testable without a display"
    )


def test_core_never_uses_module_level_random():
    """Determinism: every draw must go through GameState's own Random."""
    for path in core_modules():
        source = path.read_text(encoding="utf-8")
        assert "random.random()" not in source.replace("self.rng", "")
        assert "random.choice(" not in source.replace("self.rng", "")
