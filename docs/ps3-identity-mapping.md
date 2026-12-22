# PS3 external identity and replay protection

This is a disabled-by-default backend building block for SpyNode. It does not
enable PS3 login, create accounts, link by nickname or email, or generate a
GameSpy authentication certificate. Existing PC and PS2 paths are unchanged.

## Trust model

- Verify a ticket with the correct configured native PSN or RPCN signature
  verifier first. Only trusted backend code may call the admission function.
  A Python verifier-result dataclass is not independently a proof of signature.
- Choose a stable realm from server configuration that identifies the identity
  authority. Do not derive it from client input, a title, or a rotating key.
  Different RPCN installations must use different realms where their account
  IDs are independently assigned.
- Native PSN additionally requires an explicit status allowlist established
  from trusted protocol information. The empty default denies all PSN tickets.
- Resolve an existing operator-enrolled profile by provider, realm and numeric
  account ID. Identical PSN/RPCN names and numeric IDs imply no relationship.
  Unique profile mapping prevents implicit cross-provider linking.
  No automatic enrollment or account linking is implemented. Verify account
  ownership through an independent authorized process before enrollment.
- Banned and deleted UniSpy users are denied. A later session issuance stage
  must recheck account eligibility and enforce title-specific permissions.

## Storage and rollout

The additive migration is `common/migrations/001_ps3_identity_mapping.sql`.
Apply it only after checking the deployed schema, arranging a backup, and
testing against an isolated copy. No startup migration or production deployment
is included. Restrict table writes to the authorized backend/operator; never
expose an enrollment API that accepts unverified account IDs.

PostgreSQL is the durable replay authority rather than an evictable cache.
An enrolled identity is read and its signed-message digest is reserved using
one database transaction. Concurrent consumers cannot both reserve the same
digest within a provider/realm. The database also checks ticket times. Return
only after commit; failures deny admission. No raw ticket, passwords or keys
are stored. The replay table has an expiry index but no automated deletion;
before production, establish a retention policy that accounts for clock
rollback and ensures a ticket cannot become fresh again after deletion.

The integration workflow uses synthetic IDs and a fresh PostgreSQL 14 service,
and covers provider/realm separation, expiration, banned/deleted accounts,
persistent single-use admission and concurrent consumption.

## Remaining prerequisites

Confirm the actual MCLA service ID, trusted native PSN issuer key and ticket
status semantics on authorized hardware or reliable protocol evidence. Confirm
the RPCN authority for the chosen installation. Implement secure profile
enrollment, certificate issuance for a legitimately trusted issuer, and game
SOAP/storage and matchmaking integration. A successful admission test does
not demonstrate real PS3 or RPCS3 multiplayer compatibility.
