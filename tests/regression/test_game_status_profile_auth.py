"""Regression tests for GameStatus profile-ID lookup and wire serialization.

Load the small source methods in isolation, as in the snapshot regression
tests, so these tests need no live database or credentials.
"""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import MagicMock, sentinel


class GSException(Exception):
    pass


def load_method(path, name, namespace, class_name=None):
    tree = ast.parse(Path(path).read_text())
    body = tree.body
    if class_name is not None:
        body = next(node.body for node in body
                    if isinstance(node, ast.ClassDef) and node.name == class_name)
    method = next(node for node in body
                  if isinstance(node, ast.FunctionDef) and node.name == name)
    exec(compile(ast.Module(body=[method], type_ignores=[]), path, "exec"),
         namespace)
    return namespace[name]


class ProfileAuthTests(TestCase):
    def setUp(self):
        self.field = MagicMock()
        self.session = MagicMock()
        self.query = self.session.query.return_value
        self.filtered = self.query.where.return_value
        self.lookup = load_method(
            "src/backends/protocols/gamespy/game_status/data.py",
            "get_profile_id_by_profile_id",
            dict(Session=object, SubProfiles=SimpleNamespace(profileid=self.field),
                 GSException=GSException))
        self.build = load_method(
            "src/frontends/gamespy/protocols/game_status/contracts/responses.py",
            "build", {}, "AuthPlayerResponse")

    def test_lookup_returns_requested_profile_not_row_count(self):
        self.filtered.count.return_value = 1
        for profile_id in (1, 6, 42):
            with self.subTest(profile_id=profile_id):
                self.field.__eq__.return_value = sentinel.match
                self.assertEqual(self.lookup(profile_id, self.session), profile_id)
                self.field.__eq__.assert_called_with(profile_id)
                self.session.query.assert_called_with(self.field)
                self.query.where.assert_called_with(sentinel.match)

    def test_missing_or_ambiguous_profile_still_rejected(self):
        for count in (0, 2):
            with self.subTest(count=count):
                self.filtered.count.return_value = count
                with self.assertRaises(GSException):
                    self.lookup(6, self.session)

    def test_wire_response_contains_matched_profile_id(self):
        self.filtered.count.return_value = 1
        result = self.lookup(6, self.session)
        response = SimpleNamespace(_result=SimpleNamespace(profile_id=result, local_id=0))
        self.build(response)
        self.assertEqual(response.sending_buffer, r"\pauthr\6\lid\0\final" + "\\")


if __name__ == "__main__":
    main()
