"""Phase-one tests. PostgreSQL tests use an isolated CI-only database."""
import ast
import json
import os
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
PCM = "src/frontends/gamespy/protocols/presence_connection_manager"
BACKEND = "src/backends/routers/gamespy/presence_connection_manager.py"


class RoutingTests(unittest.TestCase):
    def test_pcm_mutations_remain_unrouted_until_authentication_is_fixed(self):
        switcher = ast.parse((ROOT / PCM / "applications/switcher.py").read_text())
        routes = ast.parse((ROOT / BACKEND).read_text())
        members = {node.attr for node in ast.walk(switcher) if isinstance(node, ast.Attribute)}
        self.assertTrue({"LOGIN", "STATUS", "ADDBLOCK"} <= members)
        self.assertFalse({"ADDBUDDY", "DELBUDDY", "AUTHADD"} & members)
        endpoints = {node.value for node in ast.walk(routes)
                     if isinstance(node, ast.Constant) and isinstance(node.value, str)}
        for name in ("AddBuddyHandler", "DelBuddyHandler", "BuddyListHandler", "BlockListHandler"):
            self.assertNotIn("/" + name, endpoints)

    def test_existing_psp_routes_are_present(self):
        source = (ROOT / "src/backends/routers/gamespy/presence_search_player.py").read_text()
        self.assertIn("/OthersHandler", source)
        self.assertIn("/OthersListHandler", source)


@unittest.skipUnless(os.getenv("BUDDY_TEST_POSTGRES") == "1", "requires isolated CI PostgreSQL")
class DatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Never point this suite at production; fixed disposable CI credentials.
        cls.config_file = tempfile.NamedTemporaryFile(mode="w", suffix=".json")
        json.dump({
            "postgresql": {"server": "127.0.0.1", "port": 5432, "database": "buddy_ci",
                           "username": "buddy_ci", "password": "test-only-password",
                           "ssl_mode": "disable", "trust_server_cert": False},
            "redis": {"server": "127.0.0.1", "port": 6379, "user": "", "password": "", "ssl": False},
            "backend": {"url": "http://127.0.0.1:8080", "token_secret_key": "test-only",
                        "token_algorithm": "HS256", "is_check_public_ip": False},
            "servers": {}, "logging": {"path": "/tmp", "min_log_level": "error"},
            "unittest": {"is_raise_except": True, "is_collect_request": False},
        }, cls.config_file)
        cls.config_file.flush()
        os.environ["UNISPY_CONFIG"] = cls.config_file.name
        from backends.library.database.pg_orm import (
            Base, ENGINE, Users, Profiles, SubProfiles, Friends, Blocked, FriendAddRequest,
        )
        from backends.protocols.gamespy.presence_connection_manager import data
        from backends.protocols.gamespy.presence_search_player import data as psp
        from sqlalchemy.orm import Session
        cls.data, cls.psp, cls.Session, cls.engine = data, psp, Session, ENGINE
        cls.Users, cls.Profiles, cls.SubProfiles = Users, Profiles, SubProfiles
        cls.Friends, cls.Blocked, cls.Request = Friends, Blocked, FriendAddRequest
        cls.tables = [x.__table__ for x in (Users, Profiles, SubProfiles, Friends, Blocked, FriendAddRequest)]
        Base.metadata.create_all(ENGINE, tables=cls.tables)

    @classmethod
    def tearDownClass(cls):
        cls.config_file.close()
        cls.engine.dispose()

    def setUp(self):
        self.db = self.Session(self.engine)
        for table in reversed(self.tables):
            self.db.execute(table.delete())
        self.db.add_all([self.Users(userid=i, email=f"player{i}@example.test", password="test")
                         for i in range(1, 5)])
        self.db.flush()
        self.db.add_all([self.Profiles(profileid=i, userid=i, nick=f"P{i}")
                         for i in range(1, 5)])
        self.db.flush()
        self.db.add_all([self.SubProfiles(subprofileid=i, profileid=i, namespaceid=7,
                        gamename="mclub3ps2", uniquenick=f"U{i}", session_key=f"test-session-{i}")
                         for i in range(1, 5)])
        self.db.add_all([
            self.Friends(friendid=30, profileid=1, targetid=2, namespaceid=7),
            self.Friends(friendid=31, profileid=1, targetid=2, namespaceid=7),
            self.Friends(friendid=32, profileid=1, targetid=3, namespaceid=8),
            self.Friends(friendid=2, profileid=3, targetid=4, namespaceid=7),
            self.Blocked(profileid=1, targetid=4, namespaceid=7),
        ])
        self.db.commit()
        self.addCleanup(self.db.close)

    def test_lists_are_scoped_distinct_integers_and_serialize(self):
        from frontends.gamespy.protocols.presence_connection_manager.contracts.results import BuddyListResult, BlockListResult
        from frontends.gamespy.protocols.presence_connection_manager.contracts.responses import BuddyListResponse, BlockListResponse
        for getter, model, response, expected, wire in (
            (self.data.get_buddy_list, BuddyListResult, BuddyListResponse, [2], r"\bdy\1\list\2\final" + "\\"),
            (self.data.get_block_list, BlockListResult, BlockListResponse, [4], r"\blk\1\list\4\final" + "\\"),
        ):
            ids = getter(1, 7, self.db)
            self.assertEqual(ids, expected)
            self.assertTrue(all(type(i) is int for i in ids))
            result = model(profile_ids=ids, operation_id=0)
            self.assertEqual(result.model_dump()["profile_ids"], expected)
            packet = response(result)
            packet.build()
            self.assertEqual(packet.sending_buffer, wire)
        self.assertEqual(self.data.get_buddy_list(4, 7, self.db), [])

    def test_session_scope_and_legacy_key(self):
        from frontends.gamespy.protocols.presence_search_player.aggregates.exceptions import GPException
        self.data.require_relationship_session(1, 7, "test-session-1", self.db)
        for owner, ns, key in ((2, 7, "test-session-1"), (1, 8, "test-session-1"),
                               (1, 7, "1111"), (1, 7, ""), (1, 7, "unknown")):
            with self.assertRaises(GPException):
                self.data.require_relationship_session(owner, ns, key, self.db)
        self.db.query(self.SubProfiles).filter_by(profileid=2).update({"session_key": "test-session-1"})
        self.db.commit()
        with self.assertRaises(GPException):
            self.data.require_relationship_session(1, 7, "test-session-1", self.db)

    def test_deletion_cannot_use_pk_or_cross_owner_namespace(self):
        from frontends.gamespy.protocols.presence_search_player.aggregates.exceptions import GPDatabaseException
        with self.assertRaises(GPDatabaseException):
            self.data.delete_friend_by_profile_id(1, 4, 7, self.db)
        self.data.delete_friend_by_profile_id(1, 2, 7, self.db)
        self.assertEqual(self.data.get_buddy_list(1, 7, self.db), [])
        self.assertEqual(self.data.get_buddy_list(1, 8, self.db), [3])
        self.assertEqual(self.data.get_buddy_list(3, 7, self.db), [4])

    def test_pending_requests_validate_relationship(self):
        from frontends.gamespy.protocols.presence_search_player.aggregates.exceptions import GPAddBuddyException
        for target in (1, 2, 4, 99):
            with self.assertRaises(GPAddBuddyException):
                self.data.add_friend_request(1, target, 7, "test", self.db)
        self.data.add_friend_request(1, 3, 7, "test", self.db)
        self.assertEqual(self.db.query(self.Request).filter_by(profileid=1, targetid=3, namespaceid=7).count(), 1)
        with self.assertRaises(GPAddBuddyException):
            self.data.add_friend_request(1, 3, 7, "test", self.db)

    def test_psp_returns_target_not_surrogate_key_and_no_email(self):
        rows = self.psp.get_friend_info_list(1, 7, "mclub3ps2", self.db)
        self.assertEqual([tuple(row) for row in rows], [(2, "P2", "U2", 2)])
        self.assertEqual(self.psp.get_friend_info_list(1, 7, "other", self.db), [])


if __name__ == "__main__":
    unittest.main()
