-- Apply once as the schema owner. Workers never run DDL.
CREATE SCHEMA IF NOT EXISTS nodera;
REVOKE ALL ON SCHEMA nodera FROM PUBLIC;
CREATE TABLE IF NOT EXISTS nodera.runs (
    run_id text PRIMARY KEY,
    config jsonb NOT NULL,
    engine_version text NOT NULL,
    last_turn integer NOT NULL,
    status text NOT NULL CHECK (status IN ('running', 'completed', 'stopped')),
    reason text,
    revision bigint NOT NULL DEFAULT 0,
    state bytea NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS nodera_status_time ON nodera.runs(status, updated_at);
CREATE TABLE IF NOT EXISTS nodera.sessions (
    run_id text NOT NULL REFERENCES nodera.runs,
    turn integer NOT NULL,
    state bytea NOT NULL,
    PRIMARY KEY(run_id, turn)
);
CREATE TABLE IF NOT EXISTS nodera.events (
    run_id text NOT NULL REFERENCES nodera.runs,
    seq bigint NOT NULL,
    event_id text NOT NULL,
    turn integer NOT NULL,
    service_id text NOT NULL,
    body text NOT NULL,
    PRIMARY KEY(run_id, seq),
    UNIQUE(run_id, event_id)
);
CREATE INDEX IF NOT EXISTS nodera_event_service ON nodera.events(run_id, service_id, turn);
CREATE TABLE IF NOT EXISTS nodera.requests (
    run_id text NOT NULL REFERENCES nodera.runs,
    actor text NOT NULL,
    request_id text NOT NULL,
    turn integer NOT NULL,
    fingerprint text NOT NULL,
    response text NOT NULL,
    PRIMARY KEY(run_id, actor, request_id),
    UNIQUE(run_id, actor, turn)
);
CREATE TABLE IF NOT EXISTS nodera.reminders (
    run_id text NOT NULL REFERENCES nodera.runs,
    actor text NOT NULL,
    schedule_id text NOT NULL,
    PRIMARY KEY(run_id, actor, schedule_id)
);

-- Public digests are independent of the private simulation ledger.
CREATE TABLE IF NOT EXISTS nodera.briefs (
    namespace text NOT NULL,
    id text NOT NULL,
    seq bigserial NOT NULL,
    body text NOT NULL,
    PRIMARY KEY (namespace,id),
    UNIQUE (namespace,seq)
);
CREATE TABLE IF NOT EXISTS nodera.deliveries (
    namespace text NOT NULL,
    id text NOT NULL,
    channel text NOT NULL,
    binding text NOT NULL,
    status text NOT NULL CHECK (status IN ('queued','sending','retry','sent','failed','unknown')),
    attempts integer NOT NULL DEFAULT 0,
    code text NOT NULL DEFAULT 'queued',
    due bigint NOT NULL DEFAULT 0,
    lease text NOT NULL DEFAULT '',
    PRIMARY KEY (namespace,id,channel),
    FOREIGN KEY (namespace,id) REFERENCES nodera.briefs(namespace,id)
);
CREATE INDEX IF NOT EXISTS delivery_queue ON nodera.deliveries(namespace,status,due,channel);
