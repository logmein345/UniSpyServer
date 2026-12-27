# Historical secret remediation: review and rollback plan

This change removes the seven legacy PostgreSQL certificate artifacts from the current tree. It does not erase Git history or make previously published private keys trustworthy. Treat the old keys as compromised; do not use them in a new deployment. No production action is part of this PR.

## Exact Gitleaks baseline

Eight individually reviewed historical fingerprints are allowlisted in `.gitleaksignore`: three WebSocket handshake nonces, three public cryptographic modulus values, and two retired PostgreSQL private-key findings from a single inherited commit. All-history scanning, redaction and failing exit codes remain enabled. Five findings (three test/authentication fixtures and two historical private-key-related findings) remain flagged until their disposition is verified. Historical origin alone is not grounds for suppressing a finding.

### PostgreSQL retirement evidence and scope

Both historical PostgreSQL keys were removed from the current draft tree. In the operator's known production UniSpy deployment, PostgreSQL TLS was disabled and no direct mount or reference was identified in the inspected configuration. The operator separately authorized quarantine of the seven files outside application bind mounts in a root-only directory after validating a fresh logical backup archive. Database readiness and container/service health checks passed afterward. The other known VPS had no running PostgreSQL process or UniSpy certificate directory; the website documentation confirms reporting uses HTTPS ingestion rather than a direct database connection. The website's live configuration and unrelated or third-party deployments were not inspected. The old keys remain publicly exposed in history and must not be reused. These exact exceptions record this scoped retirement decision, not proof of universal revocation.

## Before deployment

- Review the PR diff by filename; verify only the intended repository changes and no unexpected source changes. Keep the PR in draft until the outstanding findings and CI checks are reviewed.
- Re-run Gitleaks with the existing pinned scanner. The original 13 historical findings should reduce to the five unresolved ones; any unexpected findings remain actionable.
- In a disposable local branch or test clone, add a clearly synthetic, non-functional secret that the detector recognizes, run the scanner, and confirm it reports the new location and fails. Never publish test credentials or alter the failing-exit behavior.
- Record the exact deployed revision, local changes, container image IDs, configured mounts, and current service health. Create and verify a fresh recoverable backup/snapshot using the existing backup procedure. Verify administrative console access.
- Confirm that PostgreSQL TLS is disabled or that any required certificates are supplied through a separate, supported credential location. Review source, service configuration, and deployment overrides for dependencies; the prior filename-only review is not exhaustive.

## Production rollout (separately authorized)

- Choose a maintenance window and freeze unrelated deployments. Stop if any active dependency on the legacy keys is identified.
- Quarantine the retired material only if needed for incident review: keep it outside all application bind mounts, inaccessible to application users, and restricted to administrators. Do not read or disclose key contents. Never treat the historical keys as valid credentials.
- Apply only the reviewed, approved change to the deployed tree through the normal deployment procedure; preserve local configuration and database volumes. Avoid unintended application changes or restarts. Verify the retired files are no longer exposed through the source mounts.
- Verify containers, PostgreSQL readiness, DNS configuration, and host health; compare against the pre-deployment baseline. Watch for application errors during the maintenance window. Do not consider the change complete until these checks pass.

## Rollback

If readiness fails, service errors increase, or a dependency is unexpectedly discovered, stop the rollout. Revert the affected application/configuration changes to the recorded known-good revision and restore from the verified backup if necessary. Do not re-enable or redistribute the exposed private keys: keep their removal or isolation in place. If a legitimate service needs TLS credentials, issue replacement credentials and configure them through a restricted, out-of-tree location. If rollback would require restoring the exposed keys, stop for an explicit incident-response decision instead.

For PR-only rollback, revert the targeted review commit (or remove the reviewed fingerprint exceptions independently) without merging or deploying; do not reinstate the exposed keys. Re-run health checks after a production rollback and document the exact reason and outcome. No history rewrite is proposed here.