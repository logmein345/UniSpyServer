import ast
from ipaddress import IPv4Address
from pathlib import Path
from types import SimpleNamespace
from enum import Enum
import pytest

class Port(Enum):
    NN1 = 1
    NN2 = 2
    GP = 3

class NatError(Exception):
    pass

def configure():
    path = Path("src/backends/protocols/gamespy/natneg/helpers.py")
    tree = ast.parse(path.read_text())
    fn = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "NatProtocolHelper" for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "_configure_version2")
    scope = dict(IPv4Address=IPv4Address, NatPortType=Port, NatNegException=NatError, NatType=SimpleNamespace(UNKNOWN="unknown"))
    exec(compile(ast.Module(body=[fn], type_ignores=[]), str(path), "exec"), scope)
    return scope["_configure_version2"]

def records(use_game_port=True):
    return {p: SimpleNamespace(cookie=5, version=2, client_index=0, use_game_port=use_game_port, public_ip="8.8.8.8", public_port=1000+p.value, private_ip="192.168.1.2", private_port=2000+p.value) for p in Port}

@pytest.mark.parametrize("use_game_port, expected", [(True, 1003), (False, 1002)])
def test_endpoint_selection(use_game_port, expected):
    obj = SimpleNamespace(address_infos=records(use_game_port))
    configure()(obj)
    assert (obj.public_ip, obj.public_port, obj.nat_type) == ("8.8.8.8", expected, "unknown")

@pytest.mark.parametrize("missing", [Port.NN1, Port.NN2, Port.GP])
def test_missing_required_record(missing):
    infos = records()
    del infos[missing]
    with pytest.raises(NatError):
        configure()(SimpleNamespace(address_infos=infos))

@pytest.mark.parametrize("field,value", [("cookie", 9), ("version", 3), ("client_index", 1), ("use_game_port", False), ("public_ip", "127.0.0.1"), ("public_port", 0)])
def test_invalid_record(field, value):
    infos = records()
    setattr(infos[Port.GP], field, value)
    with pytest.raises(NatError):
        configure()(SimpleNamespace(address_infos=infos))
