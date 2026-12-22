-- Additive migration. Run explicitly against UniSpy after backup and review.
BEGIN;

CREATE TABLE unispy.ps3_external_identities (
    provider TEXT NOT NULL CHECK (provider IN ('psn', 'rpcn')),
    realm TEXT NOT NULL CHECK (realm ~ '^[a-z0-9][a-z0-9._-]{0,63}$'),
    account_id NUMERIC(20,0) NOT NULL
        CHECK (account_id BETWEEN 1 AND 18446744073709551615),
    profileid INTEGER NOT NULL UNIQUE REFERENCES unispy.profiles(profileid),
    PRIMARY KEY (provider, realm, account_id)
);

CREATE TABLE unispy.ps3_ticket_replays (
    provider TEXT NOT NULL CHECK (provider IN ('psn', 'rpcn')),
    realm TEXT NOT NULL CHECK (realm ~ '^[a-z0-9][a-z0-9._-]{0,63}$'),
    replay_id TEXT NOT NULL CHECK (replay_id ~ '^[0-9a-f]{64}$'),
    expires_at_ms BIGINT NOT NULL CHECK (expires_at_ms > 0),
    PRIMARY KEY (provider, realm, replay_id)
);

CREATE INDEX ps3_ticket_replays_expiry_idx
    ON unispy.ps3_ticket_replays (expires_at_ms);

COMMIT;
