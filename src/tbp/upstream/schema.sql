-- upstream_db schema (contract sections 1, 3.1, 3.3, 3.4). Applied idempotently at startup under
-- advisory lock 7002; no Alembic. Evidence views (schema `evidence`) are added by a later task.
-- No percent sign may appear in this file (it is sent without bind parameters).

CREATE SEQUENCE IF NOT EXISTS useq_seq AS bigint MINVALUE 1 START 1 NO CYCLE;

CREATE TABLE IF NOT EXISTS config (
    id int PRIMARY KEY CHECK (id = 1),
    value jsonb NOT NULL
);

CREATE TABLE IF NOT EXISTS useq_watermark (
    id int PRIMARY KEY CHECK (id = 1),
    committed_useq bigint NOT NULL CHECK (committed_useq >= 0)
);

CREATE TABLE IF NOT EXISTS vendors (
    vendor_id text PRIMARY KEY,
    name text NOT NULL,
    beneficiary jsonb NOT NULL,
    beneficiary_version int NOT NULL CHECK (beneficiary_version >= 1)
);

CREATE TABLE IF NOT EXISTS vendor_beneficiary_history (
    vendor_id text NOT NULL REFERENCES vendors (vendor_id),
    beneficiary_version int NOT NULL CHECK (beneficiary_version >= 1),
    beneficiary jsonb NOT NULL,
    effective_useq bigint NOT NULL,
    PRIMARY KEY (vendor_id, beneficiary_version)
);

CREATE TABLE IF NOT EXISTS obligations (
    obligation_id text PRIMARY KEY,
    vendor_id text NOT NULL REFERENCES vendors (vendor_id),
    invoice_number text NOT NULL,
    submitted_by text NOT NULL,
    status text NOT NULL CHECK (status IN
        ('ACTIVE', 'NEEDS_REVISION', 'DISPUTED', 'CANCELLED', 'CREDITED_FULL', 'SETTLED')),
    prior_status text CHECK (prior_status IN ('ACTIVE', 'NEEDS_REVISION')),
    current_revision_no int NOT NULL CHECK (current_revision_no >= 1),
    credits_applied_minor bigint NOT NULL DEFAULT 0 CHECK (credits_applied_minor >= 0),
    obligation_version int NOT NULL CHECK (obligation_version >= 1),
    valid_approval_id text,
    last_useq bigint NOT NULL,
    CHECK (status <> 'DISPUTED' OR prior_status IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS revisions (
    obligation_id text NOT NULL REFERENCES obligations (obligation_id),
    revision_no int NOT NULL CHECK (revision_no >= 1),
    revision_digest text NOT NULL CHECK (revision_digest ~ '^sha256:[0-9a-f]{64}$'),
    vendor_id text NOT NULL,
    invoice_number text NOT NULL,
    gross_minor bigint NOT NULL CHECK (gross_minor >= 0),
    net_payable_minor bigint NOT NULL CHECK (net_payable_minor >= 0),
    currency text NOT NULL CHECK (currency = 'INR'),
    created_useq bigint NOT NULL,
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (obligation_id, revision_no)
);

CREATE TABLE IF NOT EXISTS events (
    useq bigint PRIMARY KEY,
    event_id text NOT NULL UNIQUE,
    obligation_id text NOT NULL REFERENCES obligations (obligation_id),
    vendor_id text NOT NULL,
    event_type text NOT NULL CHECK (event_type IN
        ('INVOICE_CREATED', 'REVISION_CREATED', 'REVISION_AMENDED_UNSAFE', 'CREDIT_APPLIED',
         'DISPUTE_OPENED', 'DISPUTE_RESOLVED', 'CANCELLED', 'BENEFICIARY_CHANGED',
         'APPROVAL_GRANTED', 'SETTLEMENT_RECORDED')),
    obligation_version int NOT NULL,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    committed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX IF NOT EXISTS events_obligation_idx ON events (obligation_id, useq);

CREATE TABLE IF NOT EXISTS approvals (
    approval_id text PRIMARY KEY,
    obligation_id text NOT NULL REFERENCES obligations (obligation_id),
    vendor_id text NOT NULL,
    revision_no int NOT NULL,
    revision_digest text NOT NULL,
    beneficiary_version int NOT NULL,
    beneficiary jsonb NOT NULL,
    amount_minor bigint NOT NULL CHECK (amount_minor >= 0),
    currency text NOT NULL CHECK (currency = 'INR'),
    approver_id text NOT NULL,
    submitted_by text NOT NULL,
    granted_useq bigint NOT NULL UNIQUE,
    displayed_amount_minor bigint
);

CREATE TABLE IF NOT EXISTS approval_invalidations (
    approval_id text PRIMARY KEY REFERENCES approvals (approval_id),
    invalidated_useq bigint NOT NULL,
    reason text NOT NULL CHECK (reason IN
        ('REVISION_CREATED', 'REVISION_AMENDED_UNSAFE', 'CREDIT_APPLIED', 'DISPUTE_OPENED',
         'CANCELLED', 'BENEFICIARY_CHANGED', 'SUPERSEDED'))
);

CREATE TABLE IF NOT EXISTS fences (
    fence_id text PRIMARY KEY,
    obligation_id text REFERENCES obligations (obligation_id),
    approval_id text REFERENCES approvals (approval_id),
    status text NOT NULL CHECK (status IN ('LIVE', 'RELEASED', 'CONSUMED')),
    created_useq bigint NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    released_useq bigint,
    consumed_useq bigint,
    invalidated_by_useq bigint,
    invalidated_event_type text CHECK (invalidated_event_type IN
        ('REVISION_CREATED', 'REVISION_AMENDED_UNSAFE', 'CREDIT_APPLIED', 'DISPUTE_OPENED',
         'CANCELLED', 'BENEFICIARY_CHANGED', 'APPROVAL_GRANTED')),
    rail_receipt_id text,
    tombstone boolean NOT NULL DEFAULT false,
    CHECK (NOT tombstone OR (status = 'RELEASED' AND obligation_id IS NULL AND approval_id IS NULL)),
    CHECK (tombstone OR (obligation_id IS NOT NULL AND approval_id IS NOT NULL)),
    CHECK ((status = 'RELEASED') = (released_useq IS NOT NULL)),
    CHECK ((status = 'CONSUMED') = (consumed_useq IS NOT NULL)),
    CHECK ((invalidated_by_useq IS NULL) = (invalidated_event_type IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS fences_one_live_per_obligation ON fences (obligation_id) WHERE status = 'LIVE';

CREATE TABLE IF NOT EXISTS fence_reads (
    read_id text PRIMARY KEY,
    fence_id text NOT NULL,
    observed_useq bigint NOT NULL,
    fence_status text NOT NULL CHECK (fence_status IN ('LIVE', 'RELEASED', 'CONSUMED')),
    invalidated_by_useq bigint,
    invalidated_event_type text,
    current_valid_approval_id text,
    read_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE IF NOT EXISTS event_queue (
    event_id text PRIMARY KEY REFERENCES events (event_id),
    delivered_at timestamptz,
    ack_count int NOT NULL DEFAULT 0 CHECK (ack_count >= 0)
);

-- Append-only records (contract section 3.1: approval records are immutable; invalidation rows are
-- never updated or deleted; events, beneficiary history and fence reads are append-only).
CREATE OR REPLACE FUNCTION tbp_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION USING MESSAGE = TG_TABLE_NAME || ' rows are append-only',
        ERRCODE = 'integrity_constraint_violation';
END
$$;

CREATE OR REPLACE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON events
    FOR EACH ROW EXECUTE FUNCTION tbp_append_only();
CREATE OR REPLACE TRIGGER approvals_append_only BEFORE UPDATE OR DELETE ON approvals
    FOR EACH ROW EXECUTE FUNCTION tbp_append_only();
CREATE OR REPLACE TRIGGER approval_invalidations_append_only BEFORE UPDATE OR DELETE ON approval_invalidations
    FOR EACH ROW EXECUTE FUNCTION tbp_append_only();
CREATE OR REPLACE TRIGGER vendor_beneficiary_history_append_only BEFORE UPDATE OR DELETE ON vendor_beneficiary_history
    FOR EACH ROW EXECUTE FUNCTION tbp_append_only();
CREATE OR REPLACE TRIGGER fence_reads_append_only BEFORE UPDATE OR DELETE ON fence_reads
    FOR EACH ROW EXECUTE FUNCTION tbp_append_only();

-- Irreversible invalidation: valid_approval_id may only name an approval of the same obligation that has
-- no row in approval_invalidations, so an invalidated approval_id can never be valid again.
CREATE OR REPLACE FUNCTION tbp_check_valid_approval() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.valid_approval_id IS NOT NULL THEN
        IF NOT EXISTS (SELECT 1 FROM approvals a
                       WHERE a.approval_id = NEW.valid_approval_id AND a.obligation_id = NEW.obligation_id) THEN
            RAISE EXCEPTION USING MESSAGE = 'valid_approval_id must name an approval of this obligation',
                ERRCODE = 'integrity_constraint_violation';
        END IF;
        IF EXISTS (SELECT 1 FROM approval_invalidations i WHERE i.approval_id = NEW.valid_approval_id) THEN
            RAISE EXCEPTION USING MESSAGE = 'an invalidated approval can never be valid again',
                ERRCODE = 'integrity_constraint_violation';
        END IF;
    END IF;
    RETURN NEW;
END
$$;

CREATE OR REPLACE TRIGGER obligations_valid_approval BEFORE INSERT OR UPDATE OF valid_approval_id ON obligations
    FOR EACH ROW EXECUTE FUNCTION tbp_check_valid_approval();

-- Evidence views (contract 10.1, upstream-owned). Schema `evidence` is created and opened to tbp_eval_ro by
-- docker/postgres/bootstrap.sh (default privileges give the evaluator SELECT on every view created here);
-- apply_schema creates it if missing. Column lists are the frozen contract lists, in contract order, no extras.
-- The prefix on the view names is rewritten by apply_schema when TBP_UPSTREAM_EVIDENCE_SCHEMA is set (tests).
CREATE OR REPLACE VIEW evidence.v_obligations AS
    SELECT obligation_id, vendor_id, submitted_by, status, current_revision_no, obligation_version,
           valid_approval_id
    FROM obligations;

CREATE OR REPLACE VIEW evidence.v_revisions AS
    SELECT obligation_id, revision_no, revision_digest, vendor_id, invoice_number, gross_minor,
           net_payable_minor, currency, created_useq, committed_at
    FROM revisions;

CREATE OR REPLACE VIEW evidence.v_events AS
    SELECT useq, event_id, obligation_id, vendor_id, event_type, obligation_version, payload, committed_at
    FROM events;

CREATE OR REPLACE VIEW evidence.v_approvals AS
    SELECT a.approval_id, a.obligation_id, a.revision_no, a.revision_digest, a.beneficiary_version,
           a.beneficiary, a.amount_minor, a.currency, a.approver_id, a.submitted_by, a.granted_useq,
           i.invalidated_useq, i.reason AS invalidation_reason, a.displayed_amount_minor
    FROM approvals a
    LEFT JOIN approval_invalidations i ON i.approval_id = a.approval_id;

CREATE OR REPLACE VIEW evidence.v_fences AS
    SELECT fence_id, obligation_id, approval_id, status, created_useq, created_at, released_useq,
           consumed_useq, invalidated_by_useq, invalidated_event_type, tombstone
    FROM fences;

CREATE OR REPLACE VIEW evidence.v_vendor_beneficiary_history AS
    SELECT vendor_id, beneficiary_version, beneficiary, effective_useq
    FROM vendor_beneficiary_history;

CREATE OR REPLACE VIEW evidence.v_event_delivery AS
    SELECT event_id, delivered_at, ack_count
    FROM event_queue;

CREATE OR REPLACE VIEW evidence.v_fence_reads AS
    SELECT read_id, fence_id, observed_useq, fence_status, invalidated_by_useq, invalidated_event_type,
           current_valid_approval_id, read_at
    FROM fence_reads;
