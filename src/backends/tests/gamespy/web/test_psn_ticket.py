import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from backends.protocols.gamespy.web_services.psn_ticket import (
    NativePsnTrust,
    verify_psn_ticket,
)
from backends.protocols.gamespy.web_services.rpcn_ticket import TicketError

NOW = 1_800_000_000_000
SERVICE = "test-native-psn-title"
KEY_ID = b"TEST"
TRUST = NativePsnTrust(SERVICE, KEY_ID, Path("/test/key.pem"))
FAKE_DER = b"\x30\x34" + b"\x01" * 52
FAKE_SLOT = FAKE_DER.ljust(56, b"\x00")


def tlv(tag, data):
    return struct.pack(">HH", tag, len(data)) + data


def number(tag, value, length):
    return tlv(tag, value.to_bytes(length, "big"))


def body(*, version=0x21010000, service=SERVICE, account=123,
         issued=NOW - 2000, expires=NOW + 2000, name=b"test_player"):
    fields = [
        tlv(8, bytes([0xff, 0x00]) * 10),
        number(1, 0x100, 4),
        number(7, issued, 8),
        number(7, expires, 8),
        number(2, account, 8),
        tlv(4, name.ljust(32, b"\x00")),
        tlv(8, b"US\x00\x02"),
        tlv(4, b"c9\x00\x00"),
        tlv(8, service.encode().ljust(24, b"\x00")),
    ]
    if version == 0x31000000:
        fields += [tlv(0x3011, b"\x00" * 4), number(1, 0, 4),
                   tlv(0x3010, b""), tlv(0, b"")]
    else:
        fields += [number(1, 0, 4), tlv(0, b""), tlv(0, b"")]
    return tlv(0x3000, b"".join(fields))


def ticket(payload, slot=FAKE_SLOT, key_id=KEY_ID, version=0x21010000):
    content = payload + tlv(0x3002, tlv(8, key_id) + tlv(8, slot))
    return struct.pack(">II", version, len(content)) + content


class NativePsnTests(unittest.TestCase):
    def verify(self, raw, trust=TRUST):
        return verify_psn_ticket(raw, trust=trust, now_ms=NOW)

    @patch("backends.protocols.gamespy.web_services.psn_ticket._verify_signature")
    def test_versions_and_signed_message(self, signature):
        for version in (0x21010000, 0x31000000):
            raw = ticket(body(version=version), version=version)
            result = self.verify(raw)
            self.assertEqual(result.account_id, 123)
            self.assertEqual(result.online_id, "test_player")
            self.assertEqual(result.service_id, SERVICE)
            self.assertEqual(result.replay_id, hashlib.sha256(raw[:-56]).hexdigest())
            self.assertEqual(signature.call_args.args[0], raw[:-56])
            self.assertEqual(signature.call_args.args[1], FAKE_DER)
            self.assertEqual(signature.call_args.kwargs["digest"], "sha1")
            self.assertFalse(hasattr(result, "date_of_birth"))

    @patch("backends.protocols.gamespy.web_services.psn_ticket._verify_signature")
    def test_reject_unknown_issuer_malformed_padding_and_headers(self, signature):
        for raw in (
            ticket(body(), key_id=b"RPCN"),
            ticket(body(), key_id=b"\x00" * 4),
            ticket(body(), key_id=b"BAD!"),
            ticket(body(), slot=FAKE_DER + b"\x00\x01"),
            ticket(body(), slot=b"\x00" * 56),
            ticket(body(), version=0x41000000),
            ticket(body())[:-1],
        ):
            with self.assertRaises(TicketError):
                self.verify(raw)
        signature.assert_not_called()

    @patch("backends.protocols.gamespy.web_services.psn_ticket._verify_signature",
           side_effect=TicketError("invalid signature"))
    def test_reject_invalid_signature(self, signature):
        with self.assertRaises(TicketError):
            self.verify(ticket(body()))

    @patch("backends.protocols.gamespy.web_services.psn_ticket._verify_signature")
    def test_audience_and_time_and_account(self, signature):
        for payload in (body(service="wrong-title"), body(expires=NOW),
                        body(issued=NOW + 1), body(account=0),
                        body(name=b"foo\x00bar")):
            with self.assertRaises(TicketError):
                self.verify(ticket(payload))

    @patch("backends.protocols.gamespy.web_services.psn_ticket._verify_signature")
    def test_reject_rpcn_as_native_trust_profile(self, signature):
        with self.assertRaises(TicketError):
            self.verify(ticket(body(), key_id=b"RPCN"),
                        NativePsnTrust(SERVICE, b"RPCN", TRUST.public_key_path))
        signature.assert_not_called()


@unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI required")
class NativePsnOpenSSLTests(unittest.TestCase):
    def test_real_legacy_signature_verification_and_tampering(self):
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
                run("ecparam", "-name", "prime192v1", "-genkey", "-noout", "-out", priv)
                run("pkey", "-in", priv, "-pubout", "-out", pub)
            for version in (0x21010000, 0x31000000):
                payload = body(version=version)
                prefix = ticket(payload, version=version)[:-56]
                # Random ECDSA DER lengths vary; select a reference-compatible
                # 54-56 byte signature with at most two bytes of zero padding.
                for _ in range(16):
                    sig = run("dgst", "-sha1", "-sign", private, input=prefix)
                    if 54 <= len(sig) <= 56:
                        break
                else:
                    self.fail("could not produce expected legacy DER length")
                raw = ticket(payload, slot=sig.ljust(56, b"\x00"), version=version)

                def verify(data, key):
                    return verify_psn_ticket(
                        data, trust=NativePsnTrust(SERVICE, KEY_ID, key),
                        openssl_binary=openssl, now_ms=NOW,
                    )

                self.assertEqual(verify(raw, public).account_id, 123)
                with self.assertRaises(TicketError):
                    verify(raw, wrong_public)
                tampered = ticket(body(version=version, account=456),
                                  slot=sig.ljust(56, b"\x00"), version=version)
                with self.assertRaises(TicketError):
                    verify(tampered, public)


if __name__ == "__main__":
    unittest.main()
