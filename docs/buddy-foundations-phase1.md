# GameSpy buddies: phase 1 audit and foundations

Reviewed UniSpy fork master at `a38e6387da4020552b601c0f5eca74e404e856ae` and
OpenSpy Core at [221c6a7](https://github.com/openspy/openspy-core/tree/221c6a7931914362a04ffe6f374957eff2fe1bac).
This is a protocol comparison, not a port of OpenSpy code.

| Area | UniSpy before this change | OpenSpy reference |
| --- | --- | --- |
| PCM command dispatch | No addbuddy/delbuddy/authadd enum or switch cases; corresponding backend HTTP routes absent. | [GPPeer.cpp](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/GP/server/GPPeer.cpp) registers authenticated commands. |
| Request identity | Login returns a constant 1111 session key and does not establish COMPLETED on the PCM client; backend lookup builds a login result without validating the client proof in that handler. | [Auth_NickEMail_GPHash.cpp](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/GP/tasks/Auth_NickEMail_GPHash.cpp) passes both challenges and client response and receives expiring session. |
| Requests/authorization | add request persists pending rows, but no authadd handler and no incoming request notification. | [addbuddy](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/GP/server/commands/handle_addbuddy.cpp), [authadd](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/GP/server/commands/handle_authadd.cpp) derive actor from the peer. |
| Deletion | Used target profile ID as friends.friendid (surrogate PK). | [delbuddy](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/GP/server/commands/handle_delbuddy.cpp) uses authenticated actor and target. |
| List retrieval | Buddy query cross-joined blocked; both lists exposed Row objects; frontend buddy/block constructors throw. | [BuddyLookup.cpp](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/SharedTasks/src/OS/SharedTasks/Account/tasks/BuddyLookup.cpp) supports forward and reverse lookup. |
| Notifications | Status info, invitations, logout have stubs, no equivalent delivery path established. | [PresenceMessageListener.cpp](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/GP/tasks/PresenceMessageListener.cpp) routes add, authorization, status, revocation and message events to peers. |
| PSP others | Joined surrogate friendid, not targetid, and produced five columns but read seven. | [handle_others.cpp](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/search/server/commands/handle_others.cpp) looks up buddies and respects email visibility. |
| PSP otherlist | Existing arbitrary profile-ID lookup, not proven reverse buddy lookup. | [handle_otherslist.cpp](https://github.com/openspy/openspy-core/blob/221c6a7931914362a04ffe6f374957eff2fe1bac/code/search/server/commands/handle_otherslist.cpp) uses reverse lookup and visibility handling; exact client compatibility remains to be captured. |

## Scope

* Correct list filtering, return sorted distinct integer IDs, scope deletion to caller/target/namespace, validate pending request targets, reject self/duplicate/existing/blocked relationships.
* Guard existing backend PCM list/add/delete handlers against mismatched or ambiguous stored session mappings and the shared legacy session key; **do not register new PCM mutation/list routes** while authentication is incomplete.
* Correct PSP others parsing, join and result field mapping. Require the session mapping for this previously broken endpoint; account email, first and last names are not exposed (no verified privacy mask). Legacy/shared-key callers cannot retrieve the list yet. Existing otherlist and player search are unchanged.
* No login behavior changes, no new network listeners, no deployment. Backend session validation here is a prerequisite, not a full authentication or session lifetime implementation.
* Existing frontend addblock request is incomplete and its backend block namespace lookup is suspect; do not claim block mutation support. The login SDK revision hook still calls stub list handlers and status-info; that is separate from the corrected backend list storage.

## Database compatibility

The repository bootstrap `common/UniSpy_pg.sql` and ORM `src/backends/library/database/pg_orm.py` already define friends, blocked, addrequests, profiles and subprofiles. Production table names were independently observed, not their constraints. The patch requires no DDL or data backfill. The SQL bootstrap uses serial row IDs and integer target/namespace IDs; addrequests.status is smallint and the ORM supplies the pending enum. The ORM declares some foreign keys that are not necessarily present in the bootstrap schema. Neither inspected definition establishes a unique relationship triple; simultaneous request insertion can still race. Before enabling routes, review production/staging constraints and duplicate rows (do not silently delete data), add unique constraints with a reviewed migration if appropriate.

## Validation and next steps

Run `python -m unittest discover -s tests/regression -p test_buddy_foundations.py -v`.
CI enables the database suite against a dedicated PostgreSQL 14 service using actual ORM models.
Local execution without dependencies/DB runs static route checks only. The database suite is not a production schema migration test.

Next: verify client challenge proof, unique unpredictable session creation, expiry/revocation and authenticated client state without regressing MC3 login; bind relationship commands to that state; complete login list handlers, pending request retrieval, authadd, acceptance transaction and notifications; validate PSP older/newer protocol variants and privacy; then test two clients on staging. Verify that login, lobby creation and NATNEG continue working. No claim that MC3 buddies work yet.
