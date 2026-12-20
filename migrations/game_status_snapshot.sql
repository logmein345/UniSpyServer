-- Run as the application role in the database and schema used by the ORM.
-- Reports may contain private player data. Restrict access and retention.
BEGIN;
CREATE TABLE IF NOT EXISTS game_status_snapshot (
    id SERIAL PRIMARY KEY,
    connection_id INTEGER,
    session_key VARCHAR,
    game_name VARCHAR,
    game_data JSONB,
    update_time TIMESTAMP WITHOUT TIME ZONE NOT NULL
);
CREATE INDEX IF NOT EXISTS game_status_snapshot_lookup
    ON game_status_snapshot (session_key, game_name);
COMMIT;
