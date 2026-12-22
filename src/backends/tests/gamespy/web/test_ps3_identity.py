"""Synthetic identities only; integration tests use a fresh dedicated database."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from contextlib import closing
import hashlib
import os
from pathlib import Path
import threading
import time
import unittest

from backends.protocols.gamespy.web_services.ps3_identity import (
    IdentityError, consume_verified_ticket,
)
from backends.protocols.gamespy.web_services.rpcn_ticket import VerifiedRpcnTicket
from backends.protocols.gamespy.web_services.psn_ticket import VerifiedPsnTicket


SERVICE = "synthetic-title"
DSN = os.environ.get("PS3_IDENTITY_TEST_DSN")


def rpcn(account=1, nonce="test"):
    now = time.time_ns() // 1_000_000
    return VerifiedRpcnTicket(
        account, "same-nickname", SERVICE, now - 1000, now + 600_000,
        hashlib.sha256(nonce.encode()).hexdigest(),
    )


def psn(account=1, nonce="test"):
    base = rpcn(account, nonce)
    return VerifiedPsnTicket(
        account, base.online_id, SERVICE, 1, b"test",
        base.issued_at_ms, base.expires_at_ms, 0, base.replay_id,
    )


class ValidationTests(unittest.TestCase):
    def test_rejects_unverified_or_untrusted_metadata_before_db(self):
        def connect():
            self.fail("database must not be contacted")

        for ticket, realm, service in [
            (object(), "local", SERVICE),
            (rpcn(), "", SERVICE),
            (rpcn(), "UPPER", SERVICE),
            (rpcn(), "local", "wrong-title"),
            (rpcn(0), "local", SERVICE),
            (rpcn(2**64), "local", SERVICE),
            (rpcn(True), "local", SERVICE),
            (replace(rpcn(), replay_id="bad"), "local", SERVICE),
            (replace(rpcn(), issued_at_ms=-1), "local", SERVICE),
            (psn(), "official", SERVICE),
        ]:
            with self.subTest(ticket=type(ticket).__name__, realm=realm):
                with self.assertRaises(IdentityError):
                    consume_verified_ticket(
                        connect, ticket, realm=realm, expected_service_id=service
                    )

    def test_database_errors_are_redacted(self):
        def connect():
            raise RuntimeError("private database details")

        with self.assertRaisesRegex(IdentityError, "^identity store unavailable$"):
            consume_verified_ticket(
                connect, rpcn(), realm="local", expected_service_id=SERVICE
            )


@unittest.skipUnless(DSN, "requires a fresh dedicated PostgreSQL test database")
class PostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg2
        cls.connect = staticmethod(lambda: psycopg2.connect(DSN))
        root = Path(__file__).resolve()
        migration = next(
            parent / "common/migrations/001_ps3_identity_mapping.sql"
            for parent in root.parents
            if (parent / "common/migrations/001_ps3_identity_mapping.sql").exists()
        )
        with closing(cls.connect()) as conn:
            with conn:
                with conn.cursor() as cursor:
                    cursor.execute("SELECT current_database()")
                    if cursor.fetchone()[0] != "ps3_identity_ci":
                        raise RuntimeError("dedicated ps3_identity_ci database required")
                    # Refuse an existing schema; never drop or truncate anything.
                    cursor.execute("CREATE SCHEMA unispy")
                    cursor.execute("""
                        CREATE TABLE unispy.users (
                            userid INTEGER PRIMARY KEY,
                            banned BOOLEAN NOT NULL DEFAULT FALSE,
                            deleted BOOLEAN NOT NULL DEFAULT FALSE
                        );
                        CREATE TABLE unispy.profiles (
                            profileid INTEGER PRIMARY KEY,
                            userid INTEGER NOT NULL REFERENCES unispy.users(userid)
                        );
                    """)
            with conn:
                with conn.cursor() as cursor:
                    cursor.execute(migration.read_text(encoding="utf-8"))

    def enroll(self, provider, realm, account, profile, *, banned=False, deleted=False):
        with closing(self.connect()) as conn:
            with conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO unispy.users VALUES (%s, %s, %s)",
                        (profile, banned, deleted),
                    )
                    cursor.execute(
                        "INSERT INTO unispy.profiles VALUES (%s, %s)", (profile, profile)
                    )
                    cursor.execute(
                        "INSERT INTO unispy.ps3_external_identities VALUES (%s,%s,%s,%s)",
                        (provider, realm, account, profile),
                    )

    def consume(self, ticket, realm="local", statuses=frozenset()):
        return consume_verified_ticket(
            self.connect, ticket, realm=realm, expected_service_id=SERVICE,
            allowed_psn_statuses=statuses,
        )

    def test_provider_and_realm_separation(self):
        account = 2**64 - 1
        self.enroll("rpcn", "local", account, 10)
        self.enroll("psn", "official", account, 11)
        self.enroll("rpcn", "other", account, 12)
        self.assertEqual(self.consume(rpcn(account, "same")).profileid, 10)
        self.assertEqual(
            self.consume(psn(account, "same"), "official", frozenset({0})).profileid, 11
        )
        self.assertEqual(self.consume(rpcn(account, "same"), "other").profileid, 12)
        with self.assertRaises(IdentityError):
            self.consume(rpcn(account, "different"), "official")

    def test_replay_persists_between_connections(self):
        self.enroll("rpcn", "local", 20, 20)
        ticket = rpcn(20, "persistent")
        self.assertEqual(self.consume(ticket).userid, 20)
        with self.assertRaisesRegex(IdentityError, "already consumed"):
            self.consume(ticket)

    def test_concurrent_replay_only_one_succeeds(self):
        self.enroll("rpcn", "local", 30, 30)
        ticket = rpcn(30, "concurrent")
        barrier = threading.Barrier(2)

        def attempt():
            barrier.wait(timeout=10)
            try:
                self.consume(ticket)
                return True
            except IdentityError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(lambda _: attempt(), range(2))), [False, True])
        with closing(self.connect()) as conn:
            with conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        "SELECT count(*) FROM unispy.ps3_ticket_replays WHERE replay_id = %s",
                        (ticket.replay_id,),
                    )
                    self.assertEqual(cursor.fetchone()[0], 1)

    def test_unlinked_banned_deleted_and_stale_rejected(self):
        self.enroll("rpcn", "local", 41, 41, banned=True)
        self.enroll("rpcn", "local", 42, 42, deleted=True)
        self.enroll("rpcn", "local", 43, 43)
        now = time.time_ns() // 1_000_000
        for ticket in [
            rpcn(40, "unlinked"),
            rpcn(41, "banned"),
            rpcn(42, "deleted"),
            replace(rpcn(43, "expired"), issued_at_ms=now - 2000, expires_at_ms=now - 1000),
            replace(rpcn(43, "future"), issued_at_ms=now + 60000),
        ]:
            with self.assertRaises(IdentityError):
                self.consume(ticket)
        self.assertEqual(self.consume(rpcn(43, "fresh")).profileid, 43)

    def test_profile_cannot_be_shared_by_default(self):
        import psycopg2
        self.enroll("rpcn", "local", 50, 50)
        with closing(self.connect()) as conn:
            with self.assertRaises(psycopg2.errors.UniqueViolation):
                with conn:
                    with conn.cursor() as cursor:
                        cursor.execute("""
                            INSERT INTO unispy.ps3_external_identities
                            VALUES ('psn', 'official', 50, 50)
                        """)


if __name__ == "__main__":
    unittest.main()
