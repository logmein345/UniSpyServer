import ast
from pathlib import Path
from unittest.mock import Mock

def make_client():
    path = Path("src/frontends/gamespy/protocols/server_browser/v2/applications/client.py")
    tree = ast.parse(path.read_text())
    method = next(n for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "on_received")
    class Base:
        def on_received(self, packet):
            self.received.append(packet)
    cls = ast.ClassDef(name="Probe", bases=[ast.Name(id="Base", ctx=ast.Load())], keywords=[], body=[method], decorator_list=[])
    scope = {"Base": Base}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[])), str(path), "exec"), scope)
    obj = scope["Probe"]()
    obj._receive_buffer = bytearray()
    obj.received = []
    obj.connection = Mock()
    obj.log_debug = Mock()
    obj.log_error = Mock()
    return obj

def test_fragmented_and_coalesced_packets():
    client = make_client()
    first, second = b"\x00\x04ab", b"\x00\x03c"
    client.on_received(first[:1])
    assert client.received == []
    client.on_received(first[1:] + second)
    assert client.received == [first, second]

def test_invalid_length_disconnects():
    client = make_client()
    client.on_received(b"\x00\x02")
    client.connection.disconnect.assert_called_once()
    assert not client._receive_buffer
