from pathlib import Path
import ast

def test_python_source_parses():
    root = Path(__file__).resolve().parents[1] / "src"
    files = list(root.rglob("*.py"))
    assert files, "No Python source found"
    for path in files:
        ast.parse(path.read_bytes(), filename=str(path))
