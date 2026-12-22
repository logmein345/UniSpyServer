# Python dependency locks

The deployment Dockerfile installs the committed, reviewed SHA-256 wheel lock for Linux x86_64 / CPython 3.12. The source manifest remains the list of direct dependencies. Other platforms need a separately resolved and audited lock; do not bypass hash checks.

To propose an update on Linux x86_64 / CPython 3.12:

1. Create an isolated virtual environment and install the checksum-pinned pip from `.github/security/pip-bootstrap.txt` using `--require-hashes --only-binary=:all: --no-deps`.
2. Set `PIP_CONFIG_FILE=/dev/null`, `PIP_CONSTRAINT` to the absolute path of `.github/security/python-denylist.txt`, and `PIP_UPLOADED_PRIOR_TO=P7D`.
3. Update the direct versions, then resolve the lock using `python .github/security/resolve_lock.py src/requirements.txt src/requirements-linux-x86_64-py312.lock.txt`. Review all changes, not just the direct dependency. The same command can generate the test tool lock using its corresponding manifest.
4. Run the lock verifier and supply-chain workflow. Both OSV and pip-audit must pass; build the Docker image and run the regressions. Never accept an unreviewed regenerated lock just to make CI pass.

The seven-day cutoff and hashes reduce supply-chain risk but are not evidence of package safety. A new release or platform needs a reviewed lock. Emergency fixes require an explicitly reviewed policy exception.

Do not store local database TLS private keys or trust material in this repository. Generate and manage deployment credentials outside source control.
