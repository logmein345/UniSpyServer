import ast
import base64
import ipaddress
import json
import secrets
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import pytest

def relay():
    path = Path("src/frontends/gamespy/protocols/query_report/applications/server_launcher.py")
    tree = ast.parse(path.read_text())
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "RelayUdpServer" for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "_relay_message")
    scope = dict(base64=base64, ipaddress=ipaddress, json=json, secrets=secrets)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), scope)
    sock = Mock()
    obj = SimpleNamespace(_config=SimpleNamespace(server_id="test"), _server=SimpleNamespace(socket=sock), _logger=Mock())
    return lambda msg: scope["_relay_message"](obj, msg), sock

def message(**changes):
    data = dict(target_query_report_id="test", target_ip_address="8.8.8.8", target_port=1234, instant_key=7, natneg_message="base64:AP+A")
    data.update(changes)
    return json.dumps(data)

@pytest.mark.parametrize("wrapped", [False, True])
def test_binary_payload_preserved(wrapped):
    send, sock = relay()
    msg = message()
    send(json.dumps(msg) if wrapped else msg)
    packet, address = sock.sendto.call_args.args
    assert address == ("8.8.8.8", 1234)
    assert packet[:7] == b"\xfe\xfd\x06\x00\x00\x00\x07"
    assert packet[11:] == b"\x00\xff\x80"

def test_wrong_server_ignored():
    send, sock = relay()
    send(message(target_query_report_id="other"))
    sock.sendto.assert_not_called()

@pytest.mark.parametrize("changes", [{"target_ip_address": "127.0.0.1"}, {"target_port": 0}, {"target_port": 65536}, {"instant_key": -1}, {"natneg_message": "base64:!"}, {"natneg_message": "base64:"}])
def test_invalid_target_or_payload_rejected(changes):
    send, sock = relay()
    with pytest.raises(ValueError):
        send(message(**changes))
    sock.sendto.assert_not_called()
