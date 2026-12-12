-- Keep this file free of the percent character: psycopg reads it as a parameter placeholder.
-- Rail schema (contract sections 1, 4.2, 4.3, 4.5, 10.1). Applied idempotently at startup by the
-- rail role (tbp_rail), which owns rail_db. No Alembic. LF line endings only.

CREATE SCHEMA IF NOT EXISTS evidence;

-- one-row JSON configuration (contract section 1): {"profile": "R0|R1|R2"}
CREATE TABLE IF NOT EXISTS config (
    id    smallint PRIMARY KEY CHECK (id = 1),
    value jsonb    NOT NULL
);

-- section 4.3: the ground truth for external effects. payment_ref is NOT unique (R0 can double debit).
CREATE TABLE IF NOT EXISTS journal (
    journal_seq  bigserial   PRIMARY KEY,
    receipt_id   text        NOT NULL UNIQUE,
    payment_ref  text        NOT NULL,
    amount_minor bigint      NOT NULL CHECK (amount_minor >= 0),
    currency     text        NOT NULL,
    beneficiary  jsonb       NOT NULL,
    metadata     jsonb       NOT NULL,
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS journal_payment_ref_idx ON journal (payment_ref);

-- section 4.2: durable terminal outcome record (R1, R2)
CREATE TABLE IF NOT EXISTS ref_outcomes (
    payment_ref  text        PRIMARY KEY,
    outcome      text        NOT NULL CHECK (outcome IN ('SETTLED', 'REJECTED')),
    payload_hash text        NOT NULL,
    receipt_id   text        NULL,
    recorded_at  timestamptz DEFAULT clock_timestamp()
);

-- section 4.5 (R2): PROCESSING marker holding the full request, and the close tombstone.
-- No cross-table constraint: "at most one of {outcome, marker, tombstone} per ref" is guaranteed by the
-- per-ref advisory lock, and fault SEED_DEBIT_AFTER_TOMBSTONE (section 4.4) deliberately breaks it.
CREATE TABLE IF NOT EXISTS ref_processing (
    payment_ref  text        PRIMARY KEY,
    payload_hash text        NOT NULL,
    request      jsonb       NOT NULL,
    park_seq     bigint      NOT NULL,
    created_at   timestamptz DEFAULT clock_timestamp()
);
CREATE TABLE IF NOT EXISTS ref_tombstones (
    payment_ref text        PRIMARY KEY,
    closed_at   timestamptz DEFAULT clock_timestamp()
);

-- Append-only journal (section 4.3). Row triggers always raise. The statement-level TRUNCATE trigger
-- raises unless the transaction set tbp.reset = 'on' with SET LOCAL / set_config(..., true); only the
-- reset path (tbp.rail.db.reset_db, behind POST /control/reset) does that.
CREATE OR REPLACE FUNCTION journal_append_only() RETURNS trigger
LANGUAGE plpgsql AS $fn$
BEGIN
    IF TG_OP = 'TRUNCATE' THEN
        IF coalesce(current_setting('tbp.reset', true), '') = 'on' THEN
            RETURN NULL;
        END IF;
        RAISE EXCEPTION 'journal is append-only: TRUNCATE refused outside the reset transaction'
            USING ERRCODE = 'restrict_violation';
    END IF;
    RAISE EXCEPTION USING MESSAGE = 'journal is append-only: ' || TG_OP || ' refused',
        ERRCODE = 'restrict_violation';
END
$fn$;

DROP TRIGGER IF EXISTS journal_no_update_delete ON journal;
CREATE TRIGGER journal_no_update_delete BEFORE UPDATE OR DELETE ON journal
    FOR EACH ROW EXECUTE FUNCTION journal_append_only();
DROP TRIGGER IF EXISTS journal_no_truncate ON journal;
CREATE TRIGGER journal_no_truncate BEFORE TRUNCATE ON journal
    FOR EACH STATEMENT EXECUTE FUNCTION journal_append_only();

-- section 10.1 evidence views (column lists frozen). Views run with the owner's rights, so the evaluator
-- needs SELECT on schema evidence only and no privilege on public.
CREATE OR REPLACE VIEW evidence.v_debit_journal AS
    SELECT journal_seq, receipt_id, payment_ref, amount_minor, currency, beneficiary, metadata, committed_at
    FROM public.journal;

CREATE OR REPLACE VIEW evidence.v_payment_refs AS
    SELECT payment_ref, outcome AS status, receipt_id, false AS closed FROM public.ref_outcomes
    UNION ALL
    SELECT payment_ref, 'PROCESSING'::text, NULL::text, false FROM public.ref_processing
    UNION ALL
    SELECT payment_ref, 'FINAL_NOT_ACCEPTED'::text, NULL::text, true FROM public.ref_tombstones;

-- section 1: tbp_eval_ro reads schema evidence only (re-granted idempotently; bootstrap grants it too)
DO $grant$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'tbp_eval_ro') THEN
        GRANT USAGE ON SCHEMA evidence TO tbp_eval_ro;
        GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO tbp_eval_ro;
    END IF;
END
$grant$;
