# Production MC2 / MC3 compatibility reconciliation

Production checkout reported `fa468ea248f776e569b222c939a3c344d6e6346f` plus local edits;
comparison base is fork master `a38e6387da4020552b601c0f5eca74e404e856ae`.
Read-only inventory and seven diffs were supplied by the operator on December 27, 2026.

Of the 31 modified tracked source files, 24 already match master exactly. Three
differ only in variable naming, formatting or comments (GameStatus profile ID
in #28, QR2 expiry/shutdown in #1 and #16). The four remaining source/test files
are reproduced byte-for-byte from the reviewed production diffs:

| File | Production Git blob |
| --- | --- |
| PCM aggregates/login_challenge.py | c955865932bd6feeac42619a2d7820f1bd23ec24 |
| PCM applications/switcher.py | 9d293a2971baa6b145d6c36c6d6506b270c6c10b |
| PCM contracts/requests.py | 6416f2243710e5707a0f08366e463ebd6f44c11f |
| frontend PCM request_tests.py | 0832ea77f3e3af9fe53bea0895651a45baf67fbd |

The untracked NATNEG test matches the version already merged through #18
(blob c99efa7096de30a4424bde978366b60440b16467). Untracked source backups
are intentionally excluded. #26 already reconciled GameStatus snapshot files
and migration; #28 already corrects the profile ID response. The production
database has the snapshot table. No live database or configuration is copied.

The PCM changes supersede the remaining PCM portion of #19; do not merge #19
wholesale. They correct the server proof, ignore unsupported invitation
registration without acknowledging or delivering it, and initialize missing
quiet flags. They do not implement credential verification or buddy requests.
#29 and other experimental or security PRs remain separate.

## Verification and release gate

The four focused standard-library regressions execute isolated source methods
without starting UniSpy services or accessing configuration. The existing
production request-parser test is carried over unchanged, but the full parser
suite requires dependencies and was not run locally. Full gameplay and clean
installation are not verified by this comparison.

Before tagging a reproducible release, update UniSpy-Deploy to select the
fork and a reviewed commit (it currently defaults to upstream), apply the
GameStatus snapshot migration for a new database, and test a fresh staging
installation with MC2/MC3 logins, stats, hosting, joining and racing. Also
verify runtime/container configuration, DNS/DNAS and any separate account
registration service; these are not represented by the source hashes.
