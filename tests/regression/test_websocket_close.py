import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from websockets.exceptions import ConnectionClosedOK, ConnectionClosedError

def test_close_logging():
    path = Path("src/frontends/gamespy/library/network/websocket_brocker.py")
    tree = ast.parse(path.read_text())
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "_listen")
    logger = Mock()
    from websockets.exceptions import ConnectionClosed
    scope = dict(GLOBAL_LOGGER=logger, ConnectionClosed=ConnectionClosed, ConnectionClosedOK=ConnectionClosedOK)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), scope)
    for exc, expected in [(ConnectionClosedOK(None,None), 0), (ConnectionClosedError(None,None), 1)]:
        subscriber = Mock()
        subscriber.recv.side_effect = exc
        scope["_listen"](SimpleNamespace(_subscriber=subscriber, _call_back_func=Mock()))
        assert logger.warn.call_count == expected
