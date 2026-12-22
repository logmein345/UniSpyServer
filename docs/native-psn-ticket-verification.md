# Native PSN ticket verification (experimental)

Physical PS3 consoles and RPCS3 are both intended first-class clients of the same future GameSpy backend, but must have separate trust configurations.

Protocol references, consulted without importing third-party code or key material:
- [Project Lighthouse ticket research](https://github.com/LBPUnion/ProjectLighthouse/blob/main/Documentation/Tickets.md)
- [NPTicket verification logic](https://github.com/LittleBigRefresh/NPTicket/blob/main/NPTicket/Verification/TicketVerifier.cs)
- [PS3 ticket format reference](https://playstationdev.wiki/ps3/X-I-5-Ticket)

The documented PSN legacy signature covers the entire ticket except the final fixed-width signature slot; it uses secp192r1 ECDSA with SHA-1, unlike RPCN's signed-body SHA-224 format. This is a compatibility-only legacy profile, not a recommendation for new cryptographic protocols. The issuer identifier and expected service must match operator-controlled configuration. PSN signing keys vary by title or series; a key for another title must not be treated as a trusted MCLA key.

The new component validates strict ticket version 2.1 (0x21010000) and 3.0 (0x31000000) layouts with 56-byte signature slots, bounded DER padding, audience, identity and validity period (maximum 24 hours in this implementation). Other layouts fail closed. It returns verified identity metadata, account status, and a replay digest; date of birth and raw ticket data are not returned. It never creates a session or authorizes an account. Actual console ticket version, format, service ID and issuer key for MCLA remain to be verified; do not claim support based on synthetic tests.

## Deployment gates

1. Independently identify a trustworthy MCLA-specific signing key/identifier and service ID. Do not use a caller-provided key, infer identity from a nickname alone, or treat arbitrary self-signed tickets as official PSN.
2. Verify a fresh physical-console ticket in a controlled test environment without logging raw ticket data or collecting PSN credentials. Do not redirect Sony login domains or weaken transport/signature verification. Confirm native ticket status and lifetime policy.
3. Implement shared atomic replay reservation, scoped by identity provider/key, enforce status policy, map verified numeric account IDs using separate PSN and RPCN namespaces, and only then issue GameSpy tokens and challenges. Linking PSN to RPCN should require proof of control of both identities.
4. Test real PS3 and RPCS3 clients independently and jointly before any production rollout. Native console patch requirements remain separate from authentication.

The tests use ephemeral synthetic EC keys; the host CI exercises both signing profiles, modified tickets and wrong keys. No public authentication endpoint, key enrollment or production change is introduced.
