"""Native PSN ticket verification for a deliberately configured title key.

Supports the documented legacy 2.1/3.0 ECDSA ticket profile. It is not
a Sony authentication service and is not wired into any login route.
"""

from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import struct
import time

from backends.protocols.gamespy.web_services.rpcn_ticket import (
    MAX_TICKET_SIZE,
    TicketError,
    _field,
    _padded_ascii,
    _tlvs,
    _verify_signature,
)

SUPPORTED_VERSIONS = (0x21010000, 0x31000000)
NATIVE_SIGNATURE_SLOT = 56
MAX_LIFETIME_MS = 24 * 60 * 60 * 1000


@dataclass(frozen=True)
class NativePsnTrust:
    service_id: str
    signature_identifier: bytes
    public_key_path: Path


@dataclass(frozen=True)
class VerifiedPsnTicket:
    account_id: int
    online_id: str
    service_id: str
    issuer_id: int
    signature_identifier: bytes
    issued_at_ms: int
    expires_at_ms: int
    status: int
    replay_id: str


def _native_der_signature(slot: bytes) -> bytes:
    """Extract the short-form DER object from the fixed zero-padded slot."""
    if len(slot) != NATIVE_SIGNATURE_SLOT or slot[0] != 0x30:
        raise TicketError("invalid native PSN signature slot")
    # A 192-bit ECDSA signature fits a short-form DER SEQUENCE. Do not strip
    # arbitrary bytes: only zero padding beyond the declared object is allowed.
    end = 2 + slot[1]
    if not 54 <= end <= len(slot) or any(slot[end:]):
        raise TicketError("invalid native PSN signature padding")
    return slot[:end]


def verify_psn_ticket(
    data: bytes,
    *,
    trust: NativePsnTrust,
    openssl_binary: Path = Path("/usr/bin/openssl"),
    now_ms: int | None = None,
) -> VerifiedPsnTicket:
    """Verify a native ticket using a pinned title/service trust configuration.

    The configured signing key and identifier must come from an independently
    trusted source, not from a received ticket. An application must still
    enforce account status and atomically reserve replay_id before granting
    access. No account/session is created here.
    """
    if not isinstance(data, bytes) or not 8 <= len(data) <= MAX_TICKET_SIZE:
        raise TicketError("invalid native PSN ticket size")
    if (
        not isinstance(trust.signature_identifier, bytes)
        or len(trust.signature_identifier) != 4
        or trust.signature_identifier in (b"RPCN", b"\x00" * 4)
        or not trust.service_id
        or len(trust.service_id) > 24
    ):
        raise TicketError("native PSN trust profile is not configured")

    version, length = struct.unpack_from(">II", data)
    if version not in SUPPORTED_VERSIONS or length != len(data) - 8:
        raise TicketError("unsupported native PSN ticket header")

    blobs = _tlvs(data[8:])
    if len(blobs) != 2 or (blobs[0][0], blobs[1][0]) != (0x3000, 0x3002):
        raise TicketError("invalid native PSN ticket sections")
    footer = _tlvs(blobs[1][1])
    if len(footer) != 2:
        raise TicketError("invalid native PSN signature footer")
    identifier = _field(footer[0], 8, 4)
    if identifier != trust.signature_identifier:
        raise TicketError("unknown native PSN signing key")
    slot = _field(footer[1], 8, NATIVE_SIGNATURE_SLOT)
    signature = _native_der_signature(slot)

    # Unlike RPCN, the legacy native PSN format covers the whole ticket
    # prefix, including both section headers and the signature field header.
    # SHA-1 is required by this legacy format, never by the RPCN verifier.
    signed_prefix = data[:-len(slot)]
    _verify_signature(
        signed_prefix, signature, trust.public_key_path, openssl_binary,
        digest="sha1",
    )

    fields = _tlvs(blobs[0][1])
    if len(fields) != (12 if version == 0x21010000 else 13):
        raise TicketError("unexpected native PSN body layout")
    _field(fields[0], 8, 20)  # Opaque binary serial, not a username.
    issuer = int.from_bytes(_field(fields[1], 1, 4), "big")
    issued = int.from_bytes(_field(fields[2], 7, 8), "big")
    expires = int.from_bytes(_field(fields[3], 7, 8), "big")
    account = int.from_bytes(_field(fields[4], 2, 8), "big")
    online = _padded_ascii(_field(fields[5], 4, 32))
    _field(fields[6], 8, 4)  # Region
    _field(fields[7], 4, 4)  # Domain
    service = _padded_ascii(_field(fields[8], 8, 24))
    if version == 0x21010000:
        status = int.from_bytes(_field(fields[9], 1, 4), "big")
        _field(fields[10], 0, 0)
        _field(fields[11], 0, 0)
    else:
        _field(fields[9], 0x3011, 4)  # Date of birth: never return or log it.
        status = int.from_bytes(_field(fields[10], 1, 4), "big")
        _field(fields[11], 0x3010, 0)
        _field(fields[12], 0, 0)

    if issuer != 0x100 or account == 0:
        raise TicketError("invalid native PSN account or network issuer")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", online):
        raise TicketError("invalid native PSN online ID")
    if service != trust.service_id:
        raise TicketError("native PSN ticket service mismatch")
    now = time.time_ns() // 1_000_000 if now_ms is None else now_ms
    if not issued <= now < expires or expires - issued > MAX_LIFETIME_MS:
        raise TicketError("native PSN ticket outside validity policy")

    return VerifiedPsnTicket(
        account, online, service, issuer, identifier, issued, expires, status,
        hashlib.sha256(signed_prefix).hexdigest(),
    )
