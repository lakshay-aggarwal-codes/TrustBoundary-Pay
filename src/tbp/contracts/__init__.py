"""Shared, lead-owned contract module (Architecture-v1 section 8.1).

Agents import from here and never edit it (contract section 14). The evaluator
re-implements canon, the revision digest, request_fingerprint and correlation_id
itself and must not import ``tbp.contracts.digest`` (Architecture-v1 section 8.1).
"""

CONTRACT_VERSION = "v1"
