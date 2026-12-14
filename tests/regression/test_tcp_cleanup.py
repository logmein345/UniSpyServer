import ast
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

@pytest.mark.parametrize("reset", [False, True])
def test_disconnect_cleans_up_socket(reset):
    path = Path("src/frontends/gamespy/library/network/tcp_handler.py")
    tree = ast.parse(path.read_text())
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "TcpHandler" for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "handle")
    conn = Mock()
    request = Mock()
    if reset:
        request.recv.side_effect = ConnectionResetError()
    else:
        request.recv.return_value = b""
    scope = dict(TcpConnection=lambda *args: conn, DATA_SIZE=1024, logging=logging)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), scope)
    scope["handle"](SimpleNamespace(request=request, server=SimpleNamespace(unispy_params=())))
    conn.on_disconnected.assert_called_once()
    request.close.assert_called_once()
