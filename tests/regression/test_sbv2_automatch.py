"""Exercise SBv2 list routing without starting the broker or production DB."""
import ast
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class ListRoutingTests(unittest.TestCase):
    def setUp(self):
        path = Path("src/backends/protocols/gamespy/server_browser/handlers.py")
        tree = ast.parse(path.read_text())
        self.data = Mock()
        self.games = Mock()
        self.scope = dict(Games=self.games, data=self.data, SBException=ValueError,
                          ServerListRequest=object, ServerFullInfoListResult=SimpleNamespace,
                          TYPE_CHECKING=False)
        self.methods = {}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == "_list_registration":
                self.load_function(node)
            if isinstance(node, ast.ClassDef) and node.name in (
                "ServerMainListHandler", "ServerFullInfoListHandler", "P2PGroupRoomListHandler"
            ):
                for method in node.body:
                    if isinstance(method, ast.FunctionDef) and method.name in ("_data_operate", "_result_construct"):
                        self.methods[node.name, method.name] = self.load_function(method)
        self.session = Mock()
        self.rows = self.session.query.return_value.where.return_value.all
        self.data.get_server_info_list_with_game_name.return_value = []
        self.data.get_peer_group_channel.return_value = []

    def load_function(self, node):
        exec(compile(ast.Module(body=[node], type_ignores=[]), "handlers.py", "exec"), self.scope)
        return self.scope[node.name]

    def run_list(self, source, target, rows, handler="ServerMainListHandler"):
        self.rows.return_value = rows
        req = SimpleNamespace(game_name=source, dev_game_name=target, keys=[], client_ip="192.0.2.1")
        obj = SimpleNamespace(_request=req, _session=self.session)
        self.methods[handler, "_data_operate"](obj)
        return obj

    def test_regular(self):
        for name in ("mclub2pc", "mclub2ps2", "mclub3ps2", "mclub4ps3"):
            obj = self.run_list(name, name, [(name, "fixture")])
            self.assertEqual(obj._secret_key, "fixture")
            self.data.get_server_info_list_with_game_name.assert_called_with(name, self.session)
        self.games.disabled.is_.assert_called_with(False)
        self.session.query.return_value.where.assert_called_with(
            self.games.gamename.in_.return_value, self.games.disabled.is_.return_value)

    def test_automatch(self):
        for handler in ("ServerMainListHandler", "ServerFullInfoListHandler", "P2PGroupRoomListHandler"):
            for target_key in (None, "distinct"):
                obj = self.run_list("mclub4ps3", "mclub4ps3am",
                                    [("mclub4ps3am", target_key), ("mclub4ps3", "fixture")], handler)
                self.assertEqual(obj._secret_key, "fixture")
                self.games.gamename.in_.assert_called_with(("mclub4ps3", "mclub4ps3am"))
                lookup = (self.data.get_peer_group_channel if handler.startswith("P2P")
                          else self.data.get_server_info_list_with_game_name)
                lookup.assert_called_with("mclub4ps3am", self.session)
                if handler == "ServerFullInfoListHandler":
                    self.methods[handler, "_result_construct"](obj)
                    self.assertEqual(obj._result.keys, [])

    def test_missing_disabled_or_ambiguous_registration(self):
        # The enabled-only query omits disabled registrations.
        for rows in ([], [("a", "fixture")], [("aam", "other")],
                     [("a", None), ("aam", "other")], [("a", ""), ("aam", None)],
                     [("a", "fixture"), ("a", "duplicate"), ("aam", None)]):
            with self.assertRaises(ValueError):
                self.run_list("a", "aam", rows)
        self.data.get_server_info_list_with_game_name.assert_not_called()

    def test_unrelated_target(self):
        with self.assertRaises(ValueError):
            self.run_list("a", "bam", [("a", "fixture"), ("bam", None)])
        self.session.query.assert_not_called()


if __name__ == "__main__":
    unittest.main()
