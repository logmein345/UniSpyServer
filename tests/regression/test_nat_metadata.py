import ast
from pathlib import Path
from types import SimpleNamespace

def test_protocol_metadata_retained():
    path = Path("src/backends/protocols/gamespy/server_browser/handlers.py")
    tree = ast.parse(path.read_text())
    methods = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_data_operate"]
    # Exercise the filtering loop independently of database queries.
    loops = [n for method in methods for n in ast.walk(method) if isinstance(n, ast.For) and ast.unparse(n.iter) == "self._caches" and "filtered_data" in ast.unparse(n)]
    assert len(loops) == 1
    cache = SimpleNamespace(data={"hostname": "test", "natneg": 1, "localip0": "192.0.2.1", "localport": 1234, "other": 7})
    scope = {"self": SimpleNamespace(_caches=[cache], _request=SimpleNamespace(keys=["hostname"]))}
    exec(compile(ast.Module(body=loops, type_ignores=[]), str(path), "exec"), scope)
    assert cache.data == {"hostname": "test", "natneg": 1, "localip0": "192.0.2.1", "localport": 1234}
