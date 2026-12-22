"""Isolated regression tests for the deployed GameStatus snapshot lifecycle.

These tests execute the source methods with in-memory stand-ins; they do not
connect to any real server or database.
"""
import ast
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import MagicMock
from uuid import uuid4


class GSException(Exception):
    pass


def _backend_method(class_name):
    path = Path("src/backends/protocols/gamespy/game_status/handlers.py")
    tree = ast.parse(path.read_text())
    cls = next(node for node in tree.body
               if isinstance(node, ast.ClassDef) and node.name == class_name)
    method = next(node for node in cls.body
                  if isinstance(node, ast.FunctionDef) and node.name == "_data_operate")
    namespace = dict(datetime=datetime, timezone=timezone,
                     GSException=GSException, GameStatusSnapShot=SimpleNamespace)
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"),
         namespace)
    return namespace["_data_operate"]


class SnapshotTests(TestCase):
    def test_lifecycle(self):
        session = MagicMock()
        request = SimpleNamespace(connection_id=2, snapshot_id=uuid4(),
                                  game_name="synthetic")
        _backend_method("NewGameHandler")(
            SimpleNamespace(_request=request, _session=session))
        created = session.add.call_args.args[0]
        self.assertEqual(created.connection_id, 2)
        self.assertEqual(created.game_data, {"done": False, "updates": 0})

        row = SimpleNamespace(connection_id=2, game_data=created.game_data)
        lookup = session.query.return_value.filter_by.return_value.with_for_update.return_value
        lookup.one_or_none.return_value = row
        request.is_done = False
        request.game_data = "synthetic"
        request.game_data_dict = {"result": "synthetic"}
        handler = SimpleNamespace(_request=request, _session=session)
        update = _backend_method("UpdateGameHandler")
        update(handler)
        self.assertEqual(row.game_data["updates"], 1)

        request.connection_id = 3
        with self.assertRaises(GSException):
            update(handler)
        request.connection_id = 2
        request.is_done = True
        update(handler)
        with self.assertRaises(GSException):
            update(handler)
        lookup.one_or_none.return_value = None
        with self.assertRaises(GSException):
            update(handler)


if __name__ == "__main__":
    main()
