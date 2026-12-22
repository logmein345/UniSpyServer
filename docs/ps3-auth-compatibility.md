# PS3 GameSpy compatibility: initial investigation

Target: Midnight Club: Los Angeles Complete Edition (BLUS30442, 01.06).
Status: experimental, not supported for production.

## References reviewed

- UniSpy master at 1f6052dc147c4f7929722cd9b8e82603b61f751e. The last reported deployed revision is fa468ea; the live checkout has not been independently verified.
- [GameSpy-compatible SDK AuthService request and certificate validation reference](https://github.com/arves100/retrospy-sdk/blob/master/webservices/AuthService.c) (protocol reference only).
- [OpenSpy PS3 login handler at edcc2a5](https://github.com/openspy/webservices/blob/edcc2a5ee6ab4f24c53452fa8bf64dee65bf77f2/AuthService/handlers/LoginPs3Cert.py).
- [OpenSpy certificate writer reference](https://github.com/openspy/webservices/blob/edcc2a5ee6ab4f24c53452fa8bf64dee65bf77f2/AuthService/modules/CryptoWriter.py).
- [OpenSpy Sake GetMyRecords reference](https://github.com/openspy/webservices/blob/edcc2a5ee6ab4f24c53452fa8bf64dee65bf77f2/StorageService/handlers/GetMyRecords.py).

No third-party implementation or key material has been imported. Verify licenses before any future reuse.

## Findings and scope

- The SDK sends a binary ticket encoded as base64 in a nested SOAP npticket/Value field, along with gameid, partnercode, namespaceid and version. The previous UniSpy parser required a misspelled separate ps3sert field and read npticket's text instead of its nested value. This branch fixes the transport contract and tests malformed and oversized tickets; it does not authenticate them.
- UniSpy's PS3 SOAP operations are not dispatched or routed to the backend. The backend PS3 login handler remains unimplemented.
- OpenSpy's reviewed PS3 handler obtains a token/challenge using a fixed stub profile rather than verifying the NP ticket. Do not replicate that approach or issue tokens based on an unverified asserted PSN identity. The initial PS3 result is distinct from the later RemoteAuth certificate response; confirm both against actual MCLA traffic.
- UniSpy's common certificate response contains a constructed MD5-based signature field rather than a genuine issuer signature. Implement a separate, explicitly configured issuer with a fresh key and test verification against independent client/protocol fixtures. Legacy signing format is not modern security; isolate compatibility endpoints and never reuse old published keys.
- Sake routes and handlers exist, but record operations remain incomplete. Establish actual per-game schema, authorization and field semantics before writing storage operations.

## Next milestones

1. Provision an isolated local test instance and collect only operation names, lengths, and non-sensitive metadata from a dedicated test client. Never log raw tickets, credentials or authentication response bodies.
2. Define a verifiable ticket trust model (e.g. a documented RPCN issuer verification integration if available, or an explicit isolated test issuer). Reject unknown issuer, malformed, expired, wrong-audience and replayed tickets; never allow the test issuer in production.
3. Implement scoped profile mapping, token/challenge issuance and authenticated certificate responses with regression and negative tests. Enable dispatch only after those checks are implemented.
4. Implement only Sake operations observed in the client flow, with record ownership, type validation and bounded queries.
5. Develop an independently distributed RPCS3 patch using SpyNode-owned domains and the corresponding public issuer key. Do not silently downgrade transport security or collect real PSN credentials.
6. Run integration tests for auth, matchmaking, NATNEG and gameplay before proposing production deployment.

The branch intentionally does not expose a new authentication endpoint, provision keys, modify DNS, or claim MCLA support.
