"""Run from the repository root with PYTHONPATH=src python tests/test_mc3_compat.py."""
import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from frontends.gamespy.protocols.presence_connection_manager.aggregates.enums import LoginType
from frontends.gamespy.protocols.presence_connection_manager.aggregates.login_challenge import LoginChallengeProof


class CompatibilityTests(unittest.TestCase):
    def test_server_proof(self):
        verifier = "a" * 32
        user = "driver@example.invalid"
        for client in ("x" * 14, "y" * 32):
            with self.subTest(length=len(client)):
                server = "0123456789"
                proof = LoginChallengeProof(user, LoginType.NICK_EMAIL, 0, client, server, verifier)
                message = verifier + (" " * 48) + user + server + client + verifier
                self.assertEqual(proof.generate_proof(), hashlib.md5(message.encode()).hexdigest())

    def test_legacy_game_update(self):
        from backends.protocols.gamespy.game_status.handlers import UpdateGameHandler
        from backends.protocols.gamespy.game_status.requests import UpdateGameRequest
        from frontends.gamespy.protocols.game_status.aggregations.exceptions import GSException

        request = UpdateGameRequest(
            server_id=uuid4(), client_ip="127.0.0.1", client_port=1234,
            raw_request="test", snapshot_id=uuid4(), game_name="mclub3ps2",
            session_key="example", game_data="report", game_data_dict={}, is_done=True,
        )
        self.assertIsNone(request.connection_id)
        self.assertFalse(request.is_client_local_storage_available)
        handler = UpdateGameHandler(request)
        session = MagicMock()
        handler._session = session
        query = session.query.return_value
        result = query.filter_by.return_value.with_for_update.return_value
        row = SimpleNamespace(connection_id=12, game_data={"done": False, "updates": 0})
        result.one_or_none.return_value = row
        handler._data_operate()
        query.filter_by.assert_called_once_with(
            session_key=str(request.snapshot_id), game_name=request.game_name
        )
        self.assertEqual(row.game_data, {"done": True, "updates": 1, "raw": "report", "fields": {}})
        with self.assertRaises(GSException):
            handler._data_operate()
        result.one_or_none.return_value = None
        with self.assertRaises(GSException):
            handler._data_operate()


if __name__ == "__main__":
    unittest.main()
