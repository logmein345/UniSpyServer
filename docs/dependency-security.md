# December 2026 dependency security update

Production `pip-audit` reported 18 rows representing nine distinct advisory IDs:

| Package | Audit IDs | Highest listed fix | Proposed pin |
| --- | --- | --- | --- |
| Requests | PYSEC-2026-1872, PYSEC-2026-2275 | 2.33.0 | 2.34.2 |
| Starlette | PYSEC-2026-1941, PYSEC-2026-1942, PYSEC-2026-161, PYSEC-2026-2281, PYSEC-2026-2280, PYSEC-2026-249, PYSEC-2026-248 | 1.3.1 | 1.11.2 |
| FastAPI | Compatibility update | Requires Starlette >=1.6.0 in 0.170.2 | 0.170.2 |

The original two package pins were re-audited against the vulnerability database; these are the unique IDs, aliases and fixed versions it returned:

| Advisory | CVE | Fixed in |
| --- | --- | --- |
| PYSEC-2026-1872 | CVE-2024-47081 | 2.32.4 |
| PYSEC-2026-2275 | CVE-2026-25645 | 2.33.0 |
| PYSEC-2026-1941 | CVE-2025-54121 | 0.47.2 |
| PYSEC-2026-1942 | CVE-2025-62727 | 0.49.1 |
| PYSEC-2026-161 | CVE-2026-48710 | 1.0.1 |
| PYSEC-2026-2281 | CVE-2026-48818 | 1.1.0 |
| PYSEC-2026-2280 | CVE-2026-48817 | 1.1.0 |
| PYSEC-2026-249 | CVE-2026-54283 | 1.3.1 |
| PYSEC-2026-248 | CVE-2026-54282 | 1.3.0 |

On 2026-12-29 a fresh Python 3.12 virtual environment with the proposed pins and their resolved dependencies passed `pip check` and `pip-audit` (no known vulnerabilities reported). Local regression results: 33 tests passed, 8 subtests passed; 12 PS3 ticket tests passed; 2 PS3 identity validation tests passed and 5 database-backed identity tests were skipped (no dedicated PostgreSQL instance). Docker and Trivy were unavailable locally; the image scan runs in GitHub CI. The first CI scan revealed six additional distinct advisories in pip 25.0.1 (the original production `pip freeze` omitted pip); the Dockerfile now upgrades pip to 26.3.1 before installing requirements. The first Trivy gate passed the application image and `redis:latest`, but flagged fixable high/critical findings in the upstream `postgres:14` and `redis:7-alpine` images. Keep these findings visible and address their image upgrades separately; this change does not modify database or Redis versions. These results do not replace staged deployment tests.

Upstream references:

- [Requests 2.33.0 release](https://github.com/psf/requests/releases/tag/v2.33.0) and [credential leakage advisory](https://github.com/advisories/GHSA-9hjg-9r4m-mvj7).
- [Starlette URL validation advisory](https://github.com/advisories/GHSA-jp82-jpqv-5vv3) and [form parsing advisory](https://github.com/advisories/GHSA-82w8-qh3p-5jfq).
- [FastAPI 0.170.2 dependency metadata](https://github.com/fastapi/fastapi/blob/0.170.2/pyproject.toml), [strict Content-Type behavior](https://fastapi.tiangolo.com/advanced/strict-content-type/), and [Starlette release notes](https://www.starlette.io/release-notes/).

The existing frontend heartbeat serializes JSON manually. New FastAPI versions require an explicit JSON Content-Type for that request; send this header rather than weakening strict validation. Other internal JSON uploads already set the header. Public legacy SOAP requests still use the standard-library HTTP server; no game-facing protocol or database schema is being changed.

CI runs regression and ticket tests with the application requirements, audits every installed Python distribution from the built Docker image, and scans the built image and PostgreSQL/Redis image families with Trivy. All Trivy vulnerabilities are reported; the high/critical gate blocks findings with available fixes. Unfixed findings still require review. The Redis matrix includes both the production tag and the repository's unqualified Compose tag. The separate production account bridge image is not defined in this repository and needs its own scan. Mutable image tags in CI do not establish the security of existing deployments.

## Staging acceptance and rollback

- Confirm all GitHub checks pass, including existing identity integration checks.
- Retain the current image ID/tag, current source revision, and known-good backups before replacing anything.
- Build and deploy the reviewed branch to staging only, coordinating the frontend and backend versions (the backend now expects the heartbeat header). Rebuild the account bridge if it uses the same requirements or image; check its Dockerfile separately.
- Re-run `pip check`, `pip-audit` and Trivy against the **actual** staged images. Check service health, backend heartbeat registration, Redis reconnects, account registration, MC2 login/hosting/joining/racing/chat, MC3 login/stats, and SOAP/ticket paths. Verify other clients that call the internal API send JSON Content-Type.
- If tests fail, restore the previous source revision and image(s) together. No database migration is required for this change.
- Production deployment and merge remain separate owner-approved decisions.

## Vendored setuptools finding (2026-12-29)

The application image installs setuptools 84.2.1; pip-audit passes. Trivy's diagnostic JSON identified the remaining setuptools 70.3.0 finding as SBOM-derived (no package path), while the installed 84.2.1 metadata has a real file path. Upstream [pip 26.3.1 vendor inventory](https://github.com/pypa/pip/blob/26.3.1/src/pip/_vendor/vendor.txt) and [maintainer explanation](https://github.com/pypa/pip/issues/14318) establish that pip vendors only pkg_resources from setuptools, not the PackageIndex code affected by [CVE-2025-47273](https://github.com/advisories/GHSA-5rjg-fvgr-3xxf). The complete Trivy report remains unfiltered. Only the application image's high/critical blocking check treats that exact SBOM-only advisory, version and BOM reference (without a package path) as non-applicable via the reviewed Rego rule. A real installed vulnerable setuptools package with a metadata path, every other advisory, and both database/Redis image scans remain subject to the normal gate. Re-review the policy when changing the pip pin or when Trivy changes SBOM attribution; remove it when no longer needed.
