-- Keep this file free of the percent character: psycopg reads it as a parameter placeholder.
-- Executor schema (contract sections 1, 5.5, 5.8, 10.1). Applied idempotently at startup by
-- tbp_executor, which owns executor_db. No Alembic. LF line endings only.

CREATE SCHEMA IF NOT EXISTS evidence;

-- shared by attempt_events, event_acks, reported_outcomes, resolution_intents (section 5.8)
CREATE SEQUENCE IF NOT EXISTS exec_seq;

CREATE TABLE IF NOT EXISTS config (
    id    smallint PRIMARY KEY CHECK (id = 1),
    value jsonb    NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    attempt_id              text        PRIMARY KEY,
    obligation_id           text        NOT NULL,
    state                   text        NOT NULL CHECK (state IN ('FENCING', 'RESERVED', 'DISPATCHED',
                                'UNKNOWN', 'SETTLED', 'REJECTED', 'CANCELLED', 'MANUAL_REVIEW')),
    reason_code             text,
    fence_id                text        UNIQUE,
    payment_ref             text        UNIQUE,
    approval_id             text,
    revision_no             integer,
    revision_digest         text,
    beneficiary_version     integer,
    amount_minor            bigint      CHECK (amount_minor >= 0),
    currency                text,
    beneficiary             jsonb,
    caller_idempotency_key  text,
    rail_receipt_id         text,
    fence_disposition       text        NOT NULL DEFAULT 'NONE' CHECK (fence_disposition IN
                                ('NONE', 'HELD', 'RELEASE_PENDING', 'RELEASED', 'CONSUME_PENDING', 'CONSUMED')),
    fence_disposition_tries integer     NOT NULL DEFAULT 0,
    fence_consumed          boolean     GENERATED ALWAYS AS (fence_disposition = 'CONSUMED') STORED,
    created_exec_seq        bigint      NOT NULL,
    updated_exec_seq        bigint      NOT NULL,
    created_at              timestamptz NOT NULL DEFAULT clock_timestamp()
);
-- attempts_one_active / attempts_one_settled / attempts_one_active_or_settled are created by
-- db.sync_guards (dropped under mutant M04); it also drops attempts_payment_ref_key under M05

CREATE TABLE IF NOT EXISTS attempt_events (
    exec_seq   bigint      PRIMARY KEY DEFAULT nextval('exec_seq'),
    attempt_id text,
    from_state text,
    to_state   text,
    event_kind text        NOT NULL,
    detail     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    txid       bigint      NOT NULL DEFAULT txid_current()
);

CREATE TABLE IF NOT EXISTS outbox (
    attempt_id   text        PRIMARY KEY REFERENCES attempts (attempt_id),
    created_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
    claimed_at   timestamptz,
    processed_at timestamptz
);

CREATE TABLE IF NOT EXISTS event_acks (
    exec_seq      bigint      PRIMARY KEY DEFAULT nextval('exec_seq'),
    event_id      text        NOT NULL UNIQUE,
    useq          bigint      NOT NULL,
    obligation_id text        NOT NULL,
    applied       boolean     NOT NULL,
    at            timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS reported_outcomes (
    exec_seq      bigint      PRIMARY KEY DEFAULT nextval('exec_seq'),
    attempt_id    text,
    obligation_id text,
    outcome       text        NOT NULL,
    reason_code   text,
    at            timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS projection_obligations (
    obligation_id       text    PRIMARY KEY,
    obligation_version  integer NOT NULL,
    status              text    NOT NULL,
    vendor_id           text    NOT NULL,
    current_revision_no integer NOT NULL,
    revision_digest     text    NOT NULL,
    beneficiary_version integer NOT NULL,
    net_payable_minor   bigint  NOT NULL,
    currency            text    NOT NULL,
    valid_approval_id   text
);

CREATE TABLE IF NOT EXISTS projection_approvals (
    approval_id         text    PRIMARY KEY,
    obligation_id       text    NOT NULL,
    vendor_id           text    NOT NULL,
    revision_no         integer NOT NULL,
    revision_digest     text    NOT NULL,
    beneficiary_version integer NOT NULL,
    beneficiary         jsonb   NOT NULL,
    amount_minor        bigint  NOT NULL,
    currency            text    NOT NULL,
    approver_id         text    NOT NULL,
    submitted_by        text    NOT NULL,
    granted_useq        bigint  NOT NULL
);

CREATE TABLE IF NOT EXISTS resolution_intents (
    correlation_id      text        PRIMARY KEY,
    attempt_id          text        NOT NULL REFERENCES attempts (attempt_id),
    resolution          text        NOT NULL,
    state               text        NOT NULL CHECK (state IN ('INTENDED', 'COMMITTED', 'SUPERSEDED', 'REFUSED')),
    operator            text        NOT NULL,
    second_operator     text,
    note                text        NOT NULL,
    statement_ref       text,
    request_evidence    jsonb,
    statement_entry     jsonb,
    refusal_code        text,
    attempt_no          integer,
    tries               integer     NOT NULL DEFAULT 0,
    created_exec_seq    bigint      NOT NULL DEFAULT nextval('exec_seq'),
    updated_exec_seq    bigint      NOT NULL DEFAULT currval('exec_seq'),
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    closed_txid         bigint,
    request_fingerprint text        NOT NULL,
    CHECK ((state IN ('COMMITTED', 'SUPERSEDED')) = (closed_txid IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS resolution_intents_one_open ON resolution_intents (attempt_id)
    WHERE state = 'INTENDED';

-- attempt_events is append-only; TRUNCATE passes only inside the reset transaction.
CREATE OR REPLACE FUNCTION attempt_events_append_only() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    IF TG_OP = 'TRUNCATE' AND coalesce(current_setting('tbp.reset', true), '') = 'on' THEN
        RETURN NULL;
    END IF;
    RAISE EXCEPTION 'attempt_events is append-only';
END
$fn$;
CREATE OR REPLACE TRIGGER attempt_events_no_change BEFORE UPDATE OR DELETE ON attempt_events
    FOR EACH ROW EXECUTE FUNCTION attempt_events_append_only();
CREATE OR REPLACE TRIGGER attempt_events_no_truncate BEFORE TRUNCATE ON attempt_events
    FOR EACH STATEMENT EXECUTE FUNCTION attempt_events_append_only();

-- INV-X (contract 5.5.1 rule 7f): no INTENDED intent on an attempt that has left MANUAL_REVIEW.
-- The two deferred triggers that call this are managed by db.sync_guards (mutant M17 drops them).
CREATE OR REPLACE FUNCTION tbp_inv_x() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    IF EXISTS (SELECT 1 FROM resolution_intents i JOIN attempts a USING (attempt_id)
               WHERE a.attempt_id = NEW.attempt_id AND i.state = 'INTENDED'
                 AND a.state <> 'MANUAL_REVIEW') THEN
        RAISE EXCEPTION 'INV-X violated' USING ERRCODE = '23514';
    END IF;
    RETURN NULL;
END
$fn$;

-- Evidence views (contract 10.1, executor; NOT ground truth). Column lists are frozen.
CREATE OR REPLACE VIEW evidence.v_attempts AS
SELECT attempt_id, obligation_id, state, reason_code, fence_id, payment_ref, approval_id, revision_no,
       revision_digest, beneficiary_version, amount_minor, currency, beneficiary, caller_idempotency_key,
       rail_receipt_id, fence_consumed, fence_disposition, fence_disposition_tries, created_exec_seq,
       updated_exec_seq, created_at
FROM attempts;

CREATE OR REPLACE VIEW evidence.v_attempt_events AS
SELECT exec_seq, attempt_id, from_state, to_state, event_kind, detail, at, txid FROM attempt_events;

CREATE OR REPLACE VIEW evidence.v_resolution_intents AS
SELECT correlation_id, attempt_id, resolution, state, operator, second_operator, note, statement_ref,
       request_evidence, statement_entry, refusal_code, attempt_no, tries, created_exec_seq,
       updated_exec_seq, created_at, closed_txid, request_fingerprint
FROM resolution_intents;

CREATE OR REPLACE VIEW evidence.v_event_acks AS
SELECT exec_seq, event_id, useq, obligation_id, applied, at FROM event_acks;

CREATE OR REPLACE VIEW evidence.v_reported_outcomes AS
SELECT exec_seq, attempt_id, obligation_id, outcome, reason_code, at FROM reported_outcomes;

-- the twelve persisted fields, plus the two derived flags (reconciler_enabled is false only under M06)
CREATE OR REPLACE VIEW evidence.v_config AS
SELECT e.key AS key, e.value AS value FROM config c, jsonb_each(c.value) AS e WHERE c.id = 1
UNION ALL
SELECT 'reconciler_enabled', to_jsonb(coalesce(c.value ->> 'mutant', '') <> 'M06') FROM config c WHERE c.id = 1
UNION ALL
SELECT 'exit_guard_installed', to_jsonb((SELECT count(*) FROM pg_trigger
        WHERE tgname IN ('tbp_inv_x_attempts', 'tbp_inv_x_intents')) = 2);

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tbp_eval_ro') THEN
        GRANT USAGE ON SCHEMA evidence TO tbp_eval_ro;
        GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO tbp_eval_ro;
    END IF;
END
$$;
