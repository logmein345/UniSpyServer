import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backends.protocols.gamespy.web_services.rpcn_ticket import (
    TicketError,
    verify_rpcn_ticket,
)

NOW = 1_800_000_000_000
SERVICE = "synthetic-mcla-service"
KEY = Path("/test/public.pem")


def tlv(tag, data):
    return struct.pack(">HH", tag, len(data)) + data


def number(tag, value, length):
    return tlv(tag, value.to_bytes(length, "big"))


def body(*, issued=NOW - 60_000, expires=NOW + 840_000,
         account=123, service=SERVICE, name=b"test_player"):
    return tlv(0x3000, b"".join([
        tlv(8, b"1".ljust(20, b"\x00")),
        number(1, 0x100, 4),
        number(7, issued, 8),
        number(7, expires, 8),
        number(2, account, 8),
        tlv(4, name.ljust(32, b"\x00")),
        tlv(8, b"br\x00\x00"),
        tlv(4, b"un\x00\x00"),
        tlv(8, service.encode().ljust(24, b"\x00")),
        number(1, 0, 4),
        tlv(0, b""),
        tlv(0, b""),
    ]))


def ticket(payload, signature=b"synthetic-signature", marker=b"RPCN"):
    data = payload + tlv(0x3002, tlv(8, marker) + tlv(8, signature))
    return struct.pack(">II", 0x21010000, len(data)) + data


class RpcnTicketTests(unittest.TestCase):
    def verify(self, raw):
        return verify_rpcn_ticket(
            raw, expected_service_id=SERVICE, public_key_path=KEY, now_ms=NOW
        )

    @patch("backends.protocols.gamespy.web_services.rpcn_ticket._verify_signature")
    def test_signed_structure_and_identity(self, verify):
        payload = body()
        result = self.verify(ticket(payload))
        self.assertEqual(result.account_id, 123)
        self.assertEqual(result.online_id, "test_player")
        self.assertEqual(result.service_id, SERVICE)
        self.assertEqual(result.replay_id, hashlib.sha256(payload).hexdigest())
        verify.assert_called_once()
        self.assertEqual(verify.call_args.args[0], payload)

    @patch("backends.protocols.gamespy.web_services.rpcn_ticket._verify_signature")
    def test_signed_data_replay_identifier_independent_of_signature(self, verify):
        first = self.verify(ticket(body(), b"first-signature"))
        second = self.verify(ticket(body(), b"second-signature"))
        self.assertEqual(first.replay_id, second.replay_id)

    @patch("backends.protocols.gamespy.web_services.rpcn_ticket._verify_signature")
    def test_reject_unsigned_and_truncated(self, verify):
        for raw in (ticket(body(), marker=b"\x00" * 4), ticket(body())[:-1],
                    b"invalid", ticket(body()) + b"trailing"):
            with self.subTest(raw=raw):
                with self.assertRaises(TicketError):
                    self.verify(raw)
        verify.assert_not_called()

    @patch("backends.protocols.gamespy.web_services.rpcn_ticket._verify_signature",
           side_effect=TicketError("invalid signature"))
    def test_signature_failure(self, verify):
        with self.assertRaises(TicketError):
            self.verify(ticket(body()))

    @patch("backends.protocols.gamespy.web_services.rpcn_ticket._verify_signature")
    def test_reject_wrong_audience_expired_future_and_invalid_identity(self, verify):
        for payload in (body(service="another-service"),
                        body(expires=NOW),
                        body(issued=NOW + 1),
                        body(issued=NOW - 1_000_000),
                        body(account=0),
                        body(name=b"test\x00spoof")):
            with self.subTest(payload=payload):
                with self.assertRaises(TicketError):
                    self.verify(ticket(payload))


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI required")
class RpcnOpenSSLTests(unittest.TestCase):
    def test_real_signature_rejects_tampering_and_wrong_key(self):
        openssl = Path(shutil.which("openssl")).resolve()
        with tempfile.TemporaryDirectory() as directory:
            private = Path(directory) / "private.pem"
            public = Path(directory) / "public.pem"
            wrong_private = Path(directory) / "wrong-private.pem"
            wrong_public = Path(directory) / "wrong-public.pem"

            def run(*args, input=None):
                return subprocess.run(
                    [str(openssl), *map(str, args)], input=input,
                    check=True, capture_output=True, timeout=10,
                ).stdout

            for priv, pub in ((private, public), (wrong_private, wrong_public)):
                run("ecparam", "-name", "secp224k1", "-genkey", "-noout", "-out", priv)
                run("pkey", "-in", priv, "-pubout", "-out", pub)
            payload = body()
            signature = run("dgst", "-sha224", "-sign", private, input=payload)
            raw = ticket(payload, signature)

            def verify(data, key):
                return verify_rpcn_ticket(
                    data, expected_service_id=SERVICE, public_key_path=key,
                    openssl_binary=openssl, now_ms=NOW,
                )

            self.assertEqual(verify(raw, public).account_id, 123)
            with self.assertRaises(TicketError):
                verify(ticket(body(account=124), signature), public)
            with self.assertRaises(TicketError):
                verify(raw, wrong_public)


if __name__ == "__main__":
    unittest.main()
