# PostgreSQL TLS deployment

Treat the old repository CA and server keys as compromised. Do not use them for any environment. Removing tracked files does not revoke credentials or clean old commits, clones, images or backups.

Before updating an existing checkout, inspect the active PostgreSQL SSL settings and container mounts. If the deployment uses the bundled files, migrate before updating. Generate a new private CA outside the deployment or use an existing trusted issuer. Issue a fresh server key and certificate with the correct DNS names. Keep the CA signing key offline, and mount the server key read-only outside the source tree with permissions suitable for PostgreSQL. Replace affected client certificates and trust roots as applicable. Verify clients connect with hostname verification and retire the previous CA everywhere it was trusted. Do not disable TLS to work around a missing file.

Keep development certificates local and unique. Never commit private keys or captured authentication requests. The history scan remains enabled. Review inherited alerts separately from current credentials.
