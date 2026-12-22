"""Internal, opt-in identity admission for cryptographically verified PS3 tickets.

This module does not verify signatures, create accounts, issue credentials, or
register a SOAP route. Only trusted backend code may pass verifier results and
server-configured trust parameters here.
"""
from contextlib import closing
from dataclasses import dataclass
import re

from backends.protocols.gamespy.web_services.psn_ticket import VerifiedPsnTicket
from backends.protocols.gamespy.web_services.rpcn_ticket import VerifiedRpcnTicket


class IdentityError(Exception):
    """Admission was denied or the identity store was unavailable."""


@dataclass(frozen=True)
class PlayerIdentity:
    provider: str
    realm: str
    account_id: int
    userid: int
    profileid: int


def consume_verified_ticket(
    connect,
    ticket,
    *,
    realm: str,
    expected_service_id: str,
    allowed_psn_statuses: frozenset[int] = frozenset(),
) -> PlayerIdentity:
    """Resolve an enrolled identity and atomically consume a verified ticket.

    connect must return a fresh, non-autocommit PostgreSQL DB-API connection.
    The realm names a stable, independently trusted identity authority, not a
    title, client-supplied value, or rotating signing key. PSN admission is
    denied unless the operator explicitly configures a verified status policy.
    A successful return is NOT a GameSpy session or a signed certificate.
    """
    if type(ticket) is VerifiedPsnTicket:
        provider = "psn"
        if (
            type(ticket.status) is not int
            or ticket.status not in allowed_psn_statuses
        ):
            raise IdentityError("ticket status not allowed")
    elif type(ticket) is VerifiedRpcnTicket:
        provider = "rpcn"
    else:
        raise IdentityError("verified ticket required")

    if not isinstance(realm, str) or not re.fullmatch(
        r"[a-z0-9][a-z0-9._-]{0,63}", realm
    ):
        raise IdentityError("invalid trust realm")
    if not expected_service_id or ticket.service_id != expected_service_id:
        raise IdentityError("ticket service not allowed")
    if (
        type(ticket.account_id) is not int
        or not 1 <= ticket.account_id <= 2**64 - 1
        or type(ticket.issued_at_ms) is not int
        or type(ticket.expires_at_ms) is not int
        or not 0 <= ticket.issued_at_ms < ticket.expires_at_ms <= 2**63 - 1
        or not isinstance(ticket.replay_id, str)
        or not re.fullmatch(r"[0-9a-f]{64}", ticket.replay_id)
    ):
        raise IdentityError("invalid verified ticket metadata")

    try:
        with closing(connect()) as conn:
            if conn.autocommit:
                raise IdentityError("transactional connection required")
            # The connection context commits only on successful exit.
            with conn:
                with conn.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT u.userid, p.profileid
                        FROM unispy.ps3_external_identities AS i
                        JOIN unispy.profiles AS p ON p.profileid = i.profileid
                        JOIN unispy.users AS u ON u.userid = p.userid
                        WHERE i.provider = %s AND i.realm = %s AND i.account_id = %s
                          AND u.banned IS FALSE AND u.deleted IS FALSE
                        FOR SHARE OF i, p, u
                        """,
                        (provider, realm, ticket.account_id),
                    )
                    row = cursor.fetchone()
                    if row is None:
                        raise IdentityError("identity not enrolled or unavailable")

                    # The unique key serializes concurrent attempts across
                    # workers. Check freshness again using the database clock.
                    cursor.execute(
                        """
                        INSERT INTO unispy.ps3_ticket_replays
                            (provider, realm, replay_id, expires_at_ms)
                        SELECT %s, %s, %s, %s
                        WHERE %s <= floor(extract(epoch FROM clock_timestamp()) * 1000)
                          AND %s > floor(extract(epoch FROM clock_timestamp()) * 1000)
                        ON CONFLICT (provider, realm, replay_id) DO NOTHING
                        RETURNING replay_id
                        """,
                        (
                            provider, realm, ticket.replay_id,
                            ticket.expires_at_ms, ticket.issued_at_ms,
                            ticket.expires_at_ms,
                        ),
                    )
                    if cursor.fetchone() is None:
                        raise IdentityError("ticket expired, premature or already consumed")
                    # A conflicting insert can wait for another transaction;
                    # check expiry once more after any such wait.
                    cursor.execute(
                        "SELECT %s > floor(extract(epoch FROM clock_timestamp()) * 1000)",
                        (ticket.expires_at_ms,),
                    )
                    if not cursor.fetchone()[0]:
                        raise IdentityError("ticket expired")
                    identity = PlayerIdentity(
                        provider, realm, ticket.account_id, row[0], row[1]
                    )
            return identity
    except IdentityError:
        raise
    except Exception:
        # No account IDs, ticket contents, credentials, or DB details in errors.
        raise IdentityError("identity store unavailable") from None
