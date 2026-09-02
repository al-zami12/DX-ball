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
    """Determinism: every draw must go through GameState's own Random. A
    substring check on 'random.random(' or 'random.choice(' would miss
    random.choices( (note the s -- the exact method the real code uses via
    self.rng), any aliased import, or a from-import -- and it could not tell
    module scope from function scope. This walks the AST instead.

    random.Random(...) itself is exempt: that's the constructor GameState
    uses to build its own owned, instance-level generator (self.rng = rng
    if rng is not None else random.Random()) -- the very thing this
    invariant requires everything else to route through, not a violation
    of it. Only calls into the hidden module-level global generator (the
    lowercase functions: random(), choice(, choices(, randint(, ...) count."""
    for path in core_modules():
        tree = ast.parse(path.read_text(encoding="utf-8"))

        random_aliases: set[str] = set()
        random_symbol_aliases: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "random":
                        random_aliases.add(alias.asname or alias.name)
            elif isinstance(node, ast.ImportFrom) and node.module == "random":
                for alias in node.names:
                    if alias.name != "Random":
                        random_symbol_aliases.add(alias.asname or alias.name)

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            is_random_module_call = (
                isinstance(func, ast.Attribute)
                and func.attr != "Random"
                and isinstance(func.value, ast.Name)
                and func.value.id in random_aliases
            )
            is_random_symbol_call = (
                isinstance(func, ast.Name) and func.id in random_symbol_aliases
            )
            assert not (is_random_module_call or is_random_symbol_call), (
                f"{path.name} calls the random module directly "
                f"({ast.dump(func)}) instead of routing through self.rng"
            )
