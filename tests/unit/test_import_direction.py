import ast
from pathlib import Path
import pytest
LAYERS = {"core": 0, "platform": 1, "domain": 2, "services": 3}
def violations(edges):
    return [(source, target) for source, target in edges if source in LAYERS and target in LAYERS and (source == "core" or LAYERS[target] > LAYERS[source])]
def test_seeded_upward_import_is_detected(): assert violations([("core", "platform")])
def test_real_tree_only_imports_downward():
    edges = []
    for path in Path("src").rglob("*.py"):
        source = path.relative_to("src").parts[0]
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            names = ([node.module] if isinstance(node, ast.ImportFrom) and node.module else []) + [name.name for name in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
            for name in names:
                if name.startswith("src."): edges.append((source, name.split(".")[1]))
    assert not violations(edges), violations(edges)
