"""Verify signed RPCN NP tickets; this module does not issue sessions."""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import time

MAX_TICKET_SIZE = 16 * 1024
MAX_LIFETIME_MS = 15 * 60 * 1000
TICKET_VERSION = 0x21010000


class TicketError(ValueError):
    """Rejected or unverifiable RPCN ticket."""


@dataclass(frozen=True)
class VerifiedRpcnTicket:
    account_id: int
    online_id: str
    service_id: str
    issued_at_ms: int
    expires_at_ms: int
    replay_id: str


def _tlvs(data: bytes):
    """Return (type, value, original TLV) entries with exact bounds."""
    entries = []
    offset = 0
    while offset < len(data):
        if len(data) - offset < 4:
            raise TicketError("truncated ticket field")
        tag, length = struct.unpack_from(">HH", data, offset)
        end = offset + 4 + length
        if end > len(data):
            raise TicketError("truncated ticket field")
        entries.append((tag, data[offset + 4:end], data[offset:end]))
        offset = end
    return entries


def _field(entry, expected_tag: int, size: int | None = None) -> bytes:
    tag, value, _ = entry
    if tag != expected_tag or (size is not None and len(value) != size):
        raise TicketError("unexpected ticket field type or size")
    return value


def _padded_ascii(value: bytes) -> str:
    plain, separator, remainder = value.partition(b"\x00")
    if separator and any(remainder):
        raise TicketError("invalid ticket string padding")
    try:
        text = plain.decode("ascii")
    except UnicodeDecodeError:
        raise TicketError("invalid ticket string") from None
    if not text or not all(32 <= ord(char) < 127 for char in text):
        raise TicketError("invalid ticket string")
    return text


def _verify_signature(
    signed_data: bytes,
    signature: bytes,
    public_key_path: Path,
    openssl_binary: Path,
    *,
    digest: str = "sha224",
) -> None:
    # Use OpenSSL instead of custom elliptic curve operations. Both paths
    # and the legacy protocol digest are selected by server code.
    if digest not in ("sha224", "sha1"):
        raise TicketError("unsupported verification digest")
    if not public_key_path.is_absolute() or not openssl_binary.is_absolute():
        raise TicketError("absolute trusted key and OpenSSL paths are required")
    if not public_key_path.is_file() or not openssl_binary.is_file():
        raise TicketError("RPCN verifier is not configured")
    try:
        with tempfile.TemporaryDirectory(prefix="rpcn-ticket-") as directory:
            signature_file = Path(directory) / "signature.der"
            signature_file.write_bytes(signature)
            result = subprocess.run(
                [
                    str(openssl_binary), "dgst", f"-{digest}", "-verify",
                    str(public_key_path), "-signature", str(signature_file),
                ],
                input=signed_data,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        raise TicketError("RPCN signature verifier unavailable") from None
    if result.returncode != 0:
        raise TicketError("invalid RPCN signature")


def verify_rpcn_ticket(
    data: bytes,
    *,
    expected_service_id: str,
    public_key_path: Path,
    openssl_binary: Path = Path("/usr/bin/openssl"),
    now_ms: int | None = None,
) -> VerifiedRpcnTicket:
    """Validate structure, trusted signature, service and time bounds.

    The caller must use an operator-pinned key for the expected RPCN issuer,
    never a key from a request. Before issuing any login session the caller
    must also atomically consume replay_id in a shared, expiring replay store.
    This verifier is intentionally not wired into a public endpoint.
    """
    if not isinstance(data, bytes) or not 8 <= len(data) <= MAX_TICKET_SIZE:
        raise TicketError("invalid ticket size")
    if not expected_service_id or len(expected_service_id) > 24:
        raise TicketError("expected service ID is not configured")
    version, length = struct.unpack_from(">II", data)
    if version != TICKET_VERSION or length != len(data) - 8:
        raise TicketError("invalid ticket header")

    blobs = _tlvs(data[8:])
    if len(blobs) != 2 or (blobs[0][0], blobs[1][0]) != (0x3000, 0x3002):
        raise TicketError("invalid RPCN ticket structure")
    signature_fields = _tlvs(blobs[1][1])
    if len(signature_fields) != 2 or _field(signature_fields[0], 8, 4) != b"RPCN":
        raise TicketError("unsigned or unknown ticket issuer")
    signature = _field(signature_fields[1], 8)
    if not 8 <= len(signature) <= 128:
        raise TicketError("invalid signature size")
    _verify_signature(blobs[0][2], signature, public_key_path, openssl_binary)

    fields = _tlvs(blobs[0][1])
    if len(fields) not in (12, 13):
        raise TicketError("unexpected RPCN user field count")
    _padded_ascii(_field(fields[0], 8, 20))
    issuer = int.from_bytes(_field(fields[1], 1, 4), "big")
    issued = int.from_bytes(_field(fields[2], 7, 8), "big")
    expires = int.from_bytes(_field(fields[3], 7, 8), "big")
    account = int.from_bytes(_field(fields[4], 2, 8), "big")
    online_id = _padded_ascii(_field(fields[5], 4, 32))
    _field(fields[6], 8, 4)  # Region
    _field(fields[7], 4, 4)  # Domain
    service = _padded_ascii(_field(fields[8], 8, 24))
    _field(fields[9], 1, 4)  # Status
    if len(fields) == 13:
        _field(fields[10], 8)  # Optional opaque cookie, never used as identity.
    _field(fields[-2], 0, 0)
    _field(fields[-1], 0, 0)

    if issuer != 0x100 or account == 0:
        raise TicketError("invalid ticket issuer or account")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", online_id):
        raise TicketError("invalid online ID")
    if service != expected_service_id:
        raise TicketError("ticket service mismatch")
    now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
    if not issued <= now < expires or expires - issued > MAX_LIFETIME_MS:
        raise TicketError("ticket is not within its validity period")

    # Derive from the signed body, not the ECDSA signature (which can have
    # equivalent encodings). A key-specific issuer namespace is required
    # when persisting this identifier in the future replay store.
    replay_id = hashlib.sha256(blobs[0][2]).hexdigest()
    return VerifiedRpcnTicket(account, online_id, service, issued, expires, replay_id)
