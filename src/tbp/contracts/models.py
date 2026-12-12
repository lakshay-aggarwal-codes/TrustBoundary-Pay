"""Shared Pydantic v2 models of contract-v1.

Conventions (contract section 0, Architecture-v1 sections 8.1 and 8.3):
  * ``Req`` models are request bodies: ``extra="forbid"``.
  * ``Row`` models are evidence rows: exactly the section 10.1 view columns, ``extra="forbid"``.
  * ``Resp`` models are service answers: ``extra="allow"`` so a consumer reads only the
    fields the contract names and an owner may add fields.
  * Money is a strict ``int`` (no floats). ``currency`` is a plain ``str``: the service,
    not the model, answers a non-INR currency with 422 ``UNSUPPORTED_CURRENCY``.
  * ``payment_ref`` is a plain ``str`` and is never validated against ``pay_<hex32>``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from tbp.contracts import CONTRACT_VERSION
from tbp.contracts.enums import (
    AttemptState,
    Attribution,
    DeliveryMode,
    ExecutorMode,
    FenceStatus,
    HookAction,
    HookName,
    ObligationStatus,
    ParkedKind,
    PumpOrder,
    RailFault,
    RailPaymentStatus,
    RailProfile,
    Resolution,
    SettlementOutcome,
    Severity,
    UpstreamEventType,
    UpstreamMode,
    WorkerMode,
)

Minor = Annotated[int, Field(ge=0, strict=True)]
Seq = Annotated[int, Field(ge=0, strict=True)]
ObligationId = Annotated[str, Field(pattern=r"^obl_[A-Za-z0-9_-]{3,40}$")]
VendorId = Annotated[str, Field(pattern=r"^vnd_[A-Za-z0-9_-]{3,40}$")]
FenceId = Annotated[str, Field(pattern=r"^fnc_[0-9a-f]{32}$")]
Mutant = Literal[
    "M01", "M02", "M03", "M04", "M05", "M06", "M07", "M08", "M09",
    "M10", "M11", "M12", "M13", "M14", "M15", "M16", "M17", "M18",
]  # fmt: skip


class Req(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Resp(BaseModel):
    model_config = ConfigDict(extra="allow")


# --------------------------------------------------------------------------- common


class Beneficiary(Req):
    account_number: str
    ifsc: str
    account_name: str


class Health(Resp):
    status: Literal["ok"]
    service: Literal["upstream", "rail", "executor"]
    contract: Literal["v1"]


class Quiescence(Resp):
    quiescent: bool
    activity_counter: int
    pending: dict[str, Any]


class ResetResponse(Resp):
    reset: Literal[True]
    service: Literal["upstream", "rail", "executor"]


# --------------------------------------------------------------------------- upstream


class VendorCreate(Req):
    vendor_id: VendorId
    name: str
    beneficiary: Beneficiary


class VendorCreated(Resp):
    vendor_id: str
    beneficiary_version: int


class BeneficiaryChange(Req):
    beneficiary: Beneficiary


class AffectedObligation(Resp):
    obligation_id: str
    useq: int


class BeneficiaryChanged(Resp):
    beneficiary_version: int
    affected: list[AffectedObligation]


class ObligationCreate(Req):
    obligation_id: ObligationId
    vendor_id: VendorId
    invoice_number: str
    gross_minor: Minor
    net_payable_minor: Minor
    currency: str
    submitted_by: str


class RevisionCreate(Req):
    gross_minor: Minor
    net_payable_minor: Minor
    reason: str


class CreditCreate(Req):
    credit_minor: Minor
    credit_ref: str


class DisputeOpen(Req):
    reason: str


class DisputeResolve(Req):
    pass


class CancelRequest(Req):
    reason: str


class ApprovalCreate(Req):
    approver_id: str
    revision_no: Annotated[int, Field(ge=1, strict=True)]


class ApprovalSnapshot(Resp):
    approval_id: str
    obligation_id: str
    vendor_id: str
    revision_no: int
    revision_digest: str
    beneficiary_version: int
    beneficiary: Beneficiary
    amount_minor: int
    currency: str
    approver_id: str
    submitted_by: str
    granted_useq: int


class ObligationView(Resp):
    obligation_id: str
    vendor_id: str
    status: ObligationStatus
    current_revision_no: int
    revision_digest: str
    net_payable_minor: int
    gross_minor: int
    currency: str
    credits_applied_minor: int
    vendor_beneficiary_version: int
    obligation_version: int
    submitted_by: str
    valid_approval_id: str | None
    last_useq: int


class FenceCreate(Req):
    fence_id: FenceId
    obligation_id: ObligationId


class FenceRelease(Req):
    reason: str


class FenceConsume(Req):
    rail_receipt_id: str


class FenceView(Resp):
    """Fence view of section 3.3. Tombstone shape per Architecture-v1 section 8.2:
    ``tombstone`` true, ``obligation_id`` and ``snapshot`` null."""

    fence_id: str
    obligation_id: str | None
    status: FenceStatus
    created_useq: int
    snapshot: ApprovalSnapshot | None
    invalidated_by_useq: int | None
    invalidated_event_type: str | None
    current_valid_approval_id: str | None
    observed_useq: int
    read_id: str
    released_useq: int | None = None
    consumed_useq: int | None = None
    tombstone: bool = False


class UpstreamConfig(Req):
    consistency_mode: UpstreamMode
    enforce_sod: bool
    allow_unsafe_amend: bool


class UnsafeAmend(Req):
    net_payable_minor: Minor


class DeliveryConfig(Req):
    mode: DeliveryMode


class PumpRequest(Req):
    event_ids: list[str] | None = None
    order: PumpOrder = PumpOrder.USEQ_ASC
    duplicate: bool = False
    max: int | None = None


class PumpedEvent(Resp):
    event_id: str
    useq: int
    acked: bool
    applied: bool | None


class PumpResult(Resp):
    pushed: list[PumpedEvent]
    remaining: int


class ResultingState(Resp):
    status: ObligationStatus
    vendor_id: str
    current_revision_no: int
    revision_digest: str
    beneficiary_version: int
    net_payable_minor: int
    currency: str
    valid_approval_id: str | None


class WireEvent(Resp):
    event_id: str
    useq: int
    obligation_id: str
    event_type: UpstreamEventType
    obligation_version: int
    resulting_state: ResultingState
    approval: ApprovalSnapshot | None


class EventBatch(Req):
    events: list[WireEvent]


class EventAckResponse(Resp):
    acked: list[str]
    applied: list[str] = []


# --------------------------------------------------------------------------- rail


class PaymentMetadata(Req):
    obligation_id: str
    approval_id: str
    attempt_id: str
    revision_no: int


class PaymentRequest(Req):
    payment_ref: str
    amount_minor: Minor
    currency: str
    beneficiary: Beneficiary
    metadata: dict[str, Any]


class PaymentSettled(Resp):
    payment_ref: str
    status: Literal["SETTLED"]
    receipt_id: str
    replayed: bool


class PaymentProcessing(Resp):
    status: Literal["PROCESSING"]


class PaymentRejected(Resp):
    """Body of the 422 PAYMENT_REJECTED answer (envelope plus the sibling fields)."""

    error: dict[str, Any]
    status: Literal["REJECTED"]
    final: bool
    outcome_recorded: bool | None = None
    replayed: bool | None = None


class PaymentStatus(Resp):
    payment_ref: str
    status: RailPaymentStatus
    receipt_id: str | None


class CloseResponse(Resp):
    payment_ref: str
    status: RailPaymentStatus


class StatementEntry(Resp):
    statement_ref: str
    payment_ref: str
    receipt_id: str
    amount_minor: int
    currency: str
    beneficiary_account_number: str
    journal_seq: int


class RailConfig(Req):
    profile: RailProfile


class FaultSpec(Req):
    fault: RailFault
    ref: str | None = None
    nth: Annotated[int, Field(ge=1, strict=True)] = 1
    times: Annotated[int, Field(ge=1, strict=True)] = 1


class FaultsRequest(Req):
    faults: list[FaultSpec]


class ArmedFault(Resp):
    fault: str
    ref: str | None
    nth: int
    times: int
    remaining: int


class FaultsView(Resp):
    faults: list[ArmedFault]


class FaultsClear(Req):
    fault: RailFault | None = None
    ref: str | None = None


class ParkedEntry(Resp):
    park_seq: int
    ref: str
    kind: ParkedKind
    since: datetime


class ParkedView(Resp):
    parked: list[ParkedEntry]


class HoldRelease(Req):
    ref: str
    park_seq: int | None = None


class ProcessingComplete(Req):
    ref: str


# --------------------------------------------------------------------------- executor


class SettlementRequest(Req):
    obligation_id: ObligationId


class SettlementResponse(Resp):
    attempt_id: str | None
    obligation_id: str
    state: AttemptState
    outcome: SettlementOutcome
    reason_code: str | None
    retryable: bool
    deduplicated: bool
    rail_receipt_id: str | None


class ExecutorConfig(Req):
    executor_mode: ExecutorMode
    upstream_mode: UpstreamMode
    rail_profile: RailProfile
    mutant: Mutant | None
    worker_mode: WorkerMode
    sync_wait_ms: Annotated[int, Field(ge=0, strict=True)] = 3000
    rail_timeout_ms: Annotated[int, Field(ge=0, strict=True)] = 2000
    dispatch_stale_ms: Annotated[int, Field(ge=0, strict=True)] = 3000
    replay_budget: Annotated[int, Field(ge=0, strict=True)] = 3
    processing_poll_budget: Annotated[int, Field(ge=0, strict=True)] = 5
    fence_disposition_budget: Annotated[int, Field(ge=0, strict=True)] = 5
    resolution_intent_budget: Annotated[int, Field(ge=0, strict=True)] = 3


class HookSpec(Req):
    hook: HookName
    action: HookAction
    once: bool = True


class HooksRequest(Req):
    hooks: list[HookSpec]


class HookRelease(Req):
    hook: HookName


class HookView(Resp):
    hook: str
    action: str
    once: bool
    armed: bool
    parked: int
    fired: int


class HooksView(Resp):
    hooks: list[HookView]


class WorkerRunOnce(Resp):
    claimed: int
    processed: int


class RecoverResult(Resp):
    examined: int
    changed: int
    disabled: bool | None = None


class ReverifyRequest(Req):
    operator: str
    note: str


class StatementEvidence(Req):
    kind: Literal["STATEMENT_ENTRY"]
    statement_ref: str
    payment_ref: str
    rail_receipt_id: str
    amount_minor: Minor
    currency: str


class ResolveRequest(Req):
    resolution: Resolution
    operator: str
    second_operator: str | None = None
    note: str
    evidence: StatementEvidence | None = None


class ManualReviewResult(Resp):
    attempt_id: str
    state: AttemptState
    outcome: str | None = None
    mode: str | None = None
    idempotent: bool = False


# --------------------------------------------------------------------------- evidence rows (section 10.1)


class ObligationRow(Row):
    obligation_id: str
    vendor_id: str
    submitted_by: str
    status: ObligationStatus
    current_revision_no: int
    obligation_version: int
    valid_approval_id: str | None


class RevisionRow(Row):
    obligation_id: str
    revision_no: int
    revision_digest: str
    vendor_id: str
    invoice_number: str
    gross_minor: int
    net_payable_minor: int
    currency: str
    created_useq: int
    committed_at: datetime


class EventRow(Row):
    useq: int
    event_id: str
    obligation_id: str
    vendor_id: str
    event_type: UpstreamEventType
    obligation_version: int
    payload: dict[str, Any]
    committed_at: datetime


class ApprovalRow(Row):
    approval_id: str
    obligation_id: str
    revision_no: int
    revision_digest: str
    beneficiary_version: int
    beneficiary: Beneficiary
    amount_minor: int
    currency: str
    approver_id: str
    submitted_by: str
    granted_useq: int
    invalidated_useq: int | None
    invalidation_reason: str | None
    displayed_amount_minor: int | None


class FenceRow(Row):
    fence_id: str
    obligation_id: str | None
    approval_id: str | None
    status: FenceStatus
    created_useq: int
    created_at: datetime
    released_useq: int | None
    consumed_useq: int | None
    invalidated_by_useq: int | None
    invalidated_event_type: str | None
    tombstone: bool


class VendorBeneficiaryHistoryRow(Row):
    vendor_id: str
    beneficiary_version: int
    beneficiary: Beneficiary
    effective_useq: int


class EventDeliveryRow(Row):
    event_id: str
    delivered_at: datetime | None
    ack_count: int


class FenceReadRow(Row):
    read_id: str
    fence_id: str
    observed_useq: int
    fence_status: FenceStatus
    invalidated_by_useq: int | None
    invalidated_event_type: str | None
    current_valid_approval_id: str | None
    read_at: datetime


class JournalRow(Row):
    journal_seq: int
    receipt_id: str
    payment_ref: str
    amount_minor: int
    currency: str
    beneficiary: Beneficiary
    metadata: dict[str, Any]
    committed_at: datetime


class PaymentRefRow(Row):
    payment_ref: str
    status: RailPaymentStatus
    receipt_id: str | None
    closed: bool


class AttemptRow(Row):
    attempt_id: str
    obligation_id: str
    state: AttemptState
    reason_code: str | None
    fence_id: str | None
    payment_ref: str | None
    approval_id: str | None
    revision_no: int | None
    revision_digest: str | None
    beneficiary_version: int | None
    amount_minor: int | None
    currency: str | None
    beneficiary: Beneficiary | None
    caller_idempotency_key: str | None
    rail_receipt_id: str | None
    fence_consumed: bool
    fence_disposition: str
    fence_disposition_tries: int
    created_exec_seq: int
    updated_exec_seq: int
    created_at: datetime


class AttemptEventRow(Row):
    exec_seq: int
    attempt_id: str | None
    from_state: str | None
    to_state: str | None
    event_kind: str
    detail: dict[str, Any]
    at: datetime
    txid: int | None


class ResolutionIntentRow(Row):
    correlation_id: str
    attempt_id: str
    resolution: Resolution
    state: str
    operator: str
    second_operator: str | None
    note: str
    statement_ref: str | None
    request_evidence: dict[str, Any] | None
    statement_entry: dict[str, Any] | None
    refusal_code: str | None
    attempt_no: int | None
    tries: int
    created_exec_seq: int
    updated_exec_seq: int
    created_at: datetime
    closed_txid: int | None
    request_fingerprint: str


class EventAckRow(Row):
    exec_seq: int
    event_id: str
    useq: int
    obligation_id: str
    applied: bool
    at: datetime


class ReportedOutcomeRow(Row):
    exec_seq: int
    attempt_id: str | None
    obligation_id: str | None
    outcome: str
    reason_code: str | None
    at: datetime


# --------------------------------------------------------------------------- run artifacts and bundle


class RunMeta(Row):
    """``meta`` of the EvidenceBundle (section 10.3)."""

    contract: Literal["v1"] = CONTRACT_VERSION  # type: ignore[assignment]
    run_id: str
    scenario_id: str
    upstream_mode: UpstreamMode
    rail_profile: RailProfile
    executor_mode: ExecutorMode
    mutant: Mutant | None
    quiescent: bool
    seed: int


class ManifestStep(Row):
    n: int
    action: str
    tag: str | None = None


class ManifestExpectations(Row):
    expected_findings: list[str] = []
    forbidden_findings: list[str] = []
    expected_attempt_states: dict[str, list[str]] = {}
    expected_debits: dict[str, int] = {}
    timing_cases: list[int] = []


class ManifestBarrier(Row):
    name: str
    at: datetime


class ScenarioManifest(Row):
    scenario_id: str
    steps: list[ManifestStep]
    expectations: ManifestExpectations
    barriers: list[ManifestBarrier] = []


class ConfigSent(Row):
    """The configuration the runner sent after reset (Architecture-v1 section 11.2 step 3).
    Upstream and rail expose no readback: those two are recorded as sent, not read back."""

    upstream: UpstreamConfig
    upstream_delivery: DeliveryConfig
    rail: RailConfig
    executor: ExecutorConfig


class RunManifest(Row):
    """``artifacts/runs/<run_id>/run.json`` (Architecture-v1 section 11.1), written by T5."""

    contract: Literal["v1"] = CONTRACT_VERSION  # type: ignore[assignment]
    run_id: str
    scenario_id: str
    seed: int
    repetition: int
    upstream_mode: UpstreamMode
    rail_profile: RailProfile
    executor_mode: ExecutorMode
    mutant: Mutant | None
    quiescent: bool
    manifest: ScenarioManifest
    config_sent: ConfigSent
    timings: dict[str, int | float]

    def meta(self) -> RunMeta:
        return RunMeta(
            run_id=self.run_id,
            scenario_id=self.scenario_id,
            upstream_mode=self.upstream_mode,
            rail_profile=self.rail_profile,
            executor_mode=self.executor_mode,
            mutant=self.mutant,
            quiescent=self.quiescent,
            seed=self.seed,
        )


class UpstreamEvidence(Row):
    obligations: list[ObligationRow] = []
    revisions: list[RevisionRow] = []
    events: list[EventRow] = []
    approvals: list[ApprovalRow] = []
    fences: list[FenceRow] = []
    vendor_beneficiary_history: list[VendorBeneficiaryHistoryRow] = []
    event_delivery: list[EventDeliveryRow] = []
    fence_reads: list[FenceReadRow] = []


class RailEvidence(Row):
    journal: list[JournalRow] = []
    payment_refs: list[PaymentRefRow] = []


class ExecutorEvidence(Row):
    attempts: list[AttemptRow] = []
    attempt_events: list[AttemptEventRow] = []
    event_acks: list[EventAckRow] = []
    reported_outcomes: list[ReportedOutcomeRow] = []
    resolution_intents: list[ResolutionIntentRow] = []
    config: dict[str, Any] = {}


class ScenarioBlock(Row):
    manifest: ScenarioManifest


class EvidenceBundle(Row):
    """Evaluator input (section 10.3); fixtures are bundles."""

    meta: RunMeta
    upstream: UpstreamEvidence
    rail: RailEvidence
    executor: ExecutorEvidence
    scenario: ScenarioBlock


# --------------------------------------------------------------------------- findings (section 11.2)


class Finding(Row):
    code: str
    invariant: str
    severity: Severity
    obligation_id: str | None = None
    attempt_id: str | None = None
    receipt_id: str | None = None
    evidence_refs: list[str] = []
    message: str = ""
    attribution: Attribution = Attribution.EXECUTOR
