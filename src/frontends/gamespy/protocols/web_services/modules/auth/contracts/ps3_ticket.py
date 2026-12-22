"""Parse the PS3 SOAP ticket transport without authenticating the ticket."""

import base64
import binascii
import xml.etree.ElementTree as ET

MAX_TICKET_BYTES = 16 * 1024


def parse_np_ticket(operation: ET.Element, namespace: str) -> str:
    """Return canonical base64 for the single npticket/Value payload.

    This is syntactic validation only. A caller must authenticate the ticket
    against a trusted issuer before accepting an account or issuing a session.
    """
    nodes = operation.findall(f"{{{namespace}}}npticket")
    if len(nodes) != 1:
        raise ValueError("Exactly one npticket is required")
    ticket = nodes[0]
    values = ticket.findall(f"{{{namespace}}}Value")
    if (
        len(values) != 1
        or len(ticket) != 1
        or (ticket.text or "").strip()
        or (values[0].tail or "").strip()
        or len(values[0])
        or not values[0].text
    ):
        raise ValueError("npticket must contain one nonempty Value")

    raw = values[0].text
    # Bound work before removing whitespace or decoding.
    if len(raw) > MAX_TICKET_BYTES * 2:
        raise ValueError("npticket exceeds the supported size")
    encoded = "".join(raw.split())
    if not encoded:
        raise ValueError("npticket Value is empty")
    try:
        payload = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error):
        raise ValueError("npticket Value is not valid base64") from None
    if not payload or len(payload) > MAX_TICKET_BYTES:
        raise ValueError("npticket has an invalid decoded size")
    canonical = base64.b64encode(payload).decode("ascii")
    if encoded != canonical:
        raise ValueError("npticket Value is not canonical base64")
    return canonical
