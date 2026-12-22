# RPCN ticket verification (experimental)

The verifier is an isolated backend component, not an enabled authentication endpoint.

## Source reference

- [RPCN ticket construction and signing](https://github.com/RipleyTom/rpcn/blob/master/src/server/client/ticket.rs)
- [RPCN ticket signing configuration](https://github.com/RipleyTom/rpcn/blob/master/rpcn.cfg)
- [Published RPCN public key](https://github.com/RipleyTom/rpcn/blob/master/ticket_public.pem)

RPCN uses a big-endian TLV structure with a signed user blob, a separate signature blob and a distinctive issuer marker. Signing can be disabled in RPCN; unsigned tickets are never accepted by this verifier. The default signing digest is SHA-224. The published EC public key identifies secp224k1, which should be verified by the deployment operator rather than trusting arbitrary keys supplied with tickets.

## Scope and security boundaries

- The verifier requires an explicitly configured, absolute path to a trusted key; it does not download or bundle a trust anchor. Confirm key fingerprint, issuer and supported digest with the RPCN operator before trusting an external instance. The public-key file is not secret, but integrity and ownership must be protected.
- OpenSSL is invoked directly (no shell), with a timeout and no captured sensitive output. It must be installed and available at the operator-configured absolute executable path. No production image or service has been changed.
- Ticket header, field lengths, signed body, signature, account identity, expected service and validity period are checked. The current supported profile specifically targets the RPCN SHA-224 ticket format. Actual MCLA service ID and live RPCN signing configuration have not been verified.
- A stable replay identifier derived from the signed body is returned. A later integration MUST atomically reserve that identifier, scoped by issuer key, until expiration, and reject reuse before issuing a session. It must not trust an asserted online ID, accept unsigned tickets, or map arbitrary identities to existing accounts.
- Synthetic test keys are ephemeral and generated only by the OpenSSL integration test. No operational secrets are included.

## Remaining work before production

Establish the actual MCLA service ID using privacy-preserving request metadata from a controlled client; confirm issuer signature and trust key independently; implement an atomic expiring replay store, persistent issuer/account-to-UniSpy mappings, secure token and partner challenge issuance and SOAP routing; test negative and positive paths; confirm compatibility with real console tickets separately. Never log raw tickets. RPCN signatures do not establish trust in official PSN tickets.

This commit does not enable PS3 login or claim multiplayer support.
