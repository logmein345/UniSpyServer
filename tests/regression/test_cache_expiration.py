from datetime import datetime, timedelta
import ast
from pathlib import Path

def test_expiry_is_five_minutes():
    path = Path("src/backends/protocols/gamespy/query_report/data.py")
    tree = ast.parse(path.read_text())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "__expire_time")
    scope = {"datetime": datetime, "timedelta": timedelta}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), scope)
    before = datetime.now() - timedelta(minutes=5)
    actual = scope["__expire_time"]()
    assert before <= actual <= datetime.now() - timedelta(minutes=5)

def test_orm_timestamp_defaults_are_callable():
    tree = ast.parse(Path("src/backends/library/database/pg_orm.py").read_text())
    defaults = [kw.value for n in ast.walk(tree) if isinstance(n, ast.Call) for kw in n.keywords if kw.arg == "default" and "datetime.now" in ast.unparse(kw.value)]
    assert defaults
    assert all(isinstance(n, ast.Attribute) for n in defaults)
