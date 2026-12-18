# CertiChain — Phase 9 Bulk Issuance, Revocation Governance & Analytics Guide

This document details **Phase 9** of CertiChain across React + Vite (`frontend/`), FastAPI (`backend/`), PostgreSQL 16 (Alembic revision `0006_phase9_bulk_rev_analytics`), ReportLab + OpenPyXL, Recharts, and `CertificateRegistry.sol` on persistent Anvil (`chainId=31337`).

---

## 1. Architecture & Governance Design Decisions

1. **Preservation of Audited `CertificateRegistry.sol` (Approach A):**
   - Rather than redeploying a new smart contract or wiping historical on-chain credentials, Phase 9 reuses the deployed `CertificateRegistry` contract (`registerCertificate`, `revokeCertificate`, `emergencyRevokeCertificate`).
   - Bulk blockchain registration sequences explicit individual Ethers.js MetaMask transactions with live pending-nonce management and displays the exact wallet signature count required before signing.
   - Partial batch success is persisted per transaction and per batch item—confirmed registrations remain valid even if later transactions are rejected or fail.

2. **Persistent PostgreSQL Batch Queue (`FOR UPDATE SKIP LOCKED`):**
   - Bulk issuance batches are queued in PostgreSQL (`certificate_issuance_batches`, `certificate_issuance_batch_items`, `batch_processing_events`) and processed by a persistent lifespan worker (`_batch_worker_loop` + `recover_interrupted_batches`) that survives container restarts.
   - Mid-batch institutional suspension is enforced before every item: if an institution is suspended mid-run, remaining unprocessed items halt safely while previously generated PDFs remain intact.

3. **Privacy-Preserving Revocation Governance:**
   - Only non-sensitive numeric reason codes (`1`–`6`, mapped via `RevocationReasonCode`) are written on-chain in `revokeCertificate(bytes32, uint8)` and `emergencyRevokeCertificate(bytes32, uint8)`.
   - Mandatory detailed internal revocation justifications stay strictly private in PostgreSQL (`certificate_revocations.reason`) and are never returned by public or employer verification APIs.
   - Suspended institutions cannot call `revokeCertificate()` directly on-chain (blocked by smart contract role state & backend checks); instead, they submit revocation requests into the Super Admin governance queue for `emergencyRevokeCertificate()` execution.

4. **Controlled Replacement Lineage & Original Hash Integrity:**
   - Replacement (`POST /api/certificates/{id}/replace`) generates a new PDF version linked to the prior certificate (`version`, `replaced_certificate_id`, `is_superseded`, `replacement_status`).
   - Finalized PDFs are never altered after SHA-256 hashing. Public verification surfaces `CERTIFICATE_SUPERSEDED` with `superseded_by_code` alongside full version history for authorized users.

---

## 2. Core Workflows (Mermaid Diagrams)

### 2.1 Bulk Certificate Issuance Workflow

```mermaid
flowchart LR
    A["Step 1: Select Students or Upload XLSX/CSV"] --> B["Steps 2-4: Type, Template & Details"]
    B --> C["Step 5: Schema & Formula-Injection Validation"]
    C --> D["Step 6: Server-Side Sample PDF Preview"]
    D --> E["Steps 7-8: Create Persistent QUEUED Batch"]
    E --> F["PostgreSQL FOR UPDATE SKIP LOCKED Worker"]
    F --> G{"Institution Approved?"}
    G -- "No (Suspended)" --> H["Halt Item FAILED + Preserve Earlier PDFs"]
    G -- "Yes" --> I["Generate QR PNG + ReportLab PDF + SHA-256"]
    I --> J["Update Batch Counters & Partial/Completed Status"]
```

### 2.2 Batch Blockchain Registration Sequence

```mermaid
sequenceDiagram
    actor Registrar
    participant UI as BulkIssuancePanel
    participant API as FastAPI /api/batches
    participant DB as PostgreSQL 16
    participant MM as MetaMask / Ethers.js
    participant SC as CertificateRegistry.sol

    Registrar->>UI: Click Register Batch On-Chain
    UI->>API: POST /api/batches/{id}/blockchain/prepare
    API->>DB: Verify APPROVED + wallet_verified + filter eligible PDFs
    API-->>UI: Return N eligible items + ABI + signature count N
    loop For each eligible certificate
        Registrar->>MM: Confirm registerCertificate(bytes32, sha256)
        MM->>SC: Submit signed tx (pending nonce)
        SC-->>MM: Tx hash & block confirmation
        UI->>API: POST /api/batches/{id}/blockchain/submit-txs
        API->>SC: Verify receipt, CertificateRegistered event & getCertificate()
        API->>DB: Mark BatchItem CONFIRMED + Certificate BLOCKCHAIN_REGISTERED
    end
```

### 2.3 Certificate Revocation State Machine

```mermaid
stateDiagram-v2
    [*] --> REQUESTED: Active institution initiates revocation
    [*] --> PENDING_ADMIN_APPROVAL: Suspended institution requests governance revocation
    REQUESTED --> AWAITING_SIGNATURE: Prepare revokeCertificate tx payload
    AWAITING_SIGNATURE --> BLOCKCHAIN_PENDING: Institution submits signed tx hash
    BLOCKCHAIN_PENDING --> REVOKED: Receipt + CertificateRevoked event verified
    BLOCKCHAIN_PENDING --> FAILED: Reverted / signature error
    BLOCKCHAIN_PENDING --> RECONCILIATION_REQUIRED: Receipt mismatch / chain reset

    PENDING_ADMIN_APPROVAL --> UNDER_REVIEW: Super Admin begins review
    UNDER_REVIEW --> REJECTED: Super Admin rejects request (mandatory remarks)
    PENDING_ADMIN_APPROVAL --> APPROVED: Super Admin approves emergency action
    UNDER_REVIEW --> APPROVED: Super Admin approves emergency action
    APPROVED --> BLOCKCHAIN_PENDING: Admin signer submits emergencyRevokeCertificate()
```

### 2.4 Suspended Institution Revocation Governance

```mermaid
sequenceDiagram
    actor SuspInst as Suspended Institution
    participant API as FastAPI /api/revocations
    participant DB as PostgreSQL 16
    actor Admin as Super Admin
    participant SC as CertificateRegistry.sol
    actor Verifier as Public Verifier

    SuspInst->>API: POST /api/revocations (cert_id, reason_code, private_reason)
    API->>DB: Lock cert + create PENDING_ADMIN_APPROVAL request
    Admin->>API: POST /api/revocations/admin/{id}/approve-and-execute
    API->>SC: Sign & send emergencyRevokeCertificate(certId, reasonCode)
    SC-->>API: Confirmed receipt + EmergencyCertificateRevoked event
    API->>DB: Update request & cert/legacy status = REVOKED + AuditLog
    Verifier->>API: GET /api/verifications/public/{certificate_code}
    API-->>Verifier: CERTIFICATE_REVOKED (Category & TxHash only; private reason hidden)
```

### 2.5 Controlled Certificate Replacement & Version Lineage

```mermaid
flowchart TD
    V1["Certificate v1 (GENERATED / BLOCKCHAIN_REGISTERED)"] --> R["POST /api/certificates/{id}/replace"]
    R --> LOCK["Mark v1 is_superseded=true + replacement_status=SUPERSEDED"]
    LOCK --> V2["Create Certificate v2 (DRAFT, replaced_certificate_id=v1.id)"]
    V2 --> GEN["Generate New PDF + Fresh QR + New SHA-256"]
    GEN --> CHAIN{"Optional On-Chain Anchor v2"}
    CHAIN --> PUB1["Public Lookup v1 -> CERTIFICATE_SUPERSEDED + superseded_by_code=v2"]
    CHAIN --> PUB2["Public Lookup v2 -> Valid Version 2 Verification Result"]
```

---

## 3. Database Schema & Migration (`0006_phase9_bulk_rev_analytics`)

New and extended PostgreSQL tables introduced in `backend/alembic/versions/0006_phase9_bulk_rev_analytics.py`:

| Table / Column | Key Fields & Constraints | Purpose |
|---|---|---|
| `certificate_issuance_batches` | `batch_code` (unique), `institution_id`, `source_mode`, `template_id`, `certificate_type`, `status` (`BatchProcessingStatus`), `total_records`, `succeeded_records`, `failed_records`, `skipped_records`, `cancellation_requested` | Persistent job state, progress counters, cancellation flag |
| `certificate_issuance_batch_items` | `batch_id`, `row_index`, `student_id`, `student_reg_number`, `status` (`BatchItemStatus`), `certificate_id`, `blockchain_status`, `tx_hash`, `error_message` | Per-row payload, isolated failures, per-item on-chain state |
| `batch_processing_events` | `batch_id`, `event_type`, `message`, `actor_user_id`, `created_at` | Persistent worker lifecycle & retry/cancellation history |
| `certificate_revocations` | `request_code` (unique), `certificate_id`, `legacy_request_id`, `credential_origin`, `institution_id`, `reason_code` (`RevocationReasonCode`), `reason`, `request_status`, `requires_admin_approval`, `supporting_doc_*`, partial unique index `uq_active_revocation_per_certificate` | Unified CertiChain + Legacy revocation request & governance record |
| `revocation_review_history` | `revocation_id`, `previous_status`, `new_status`, `actor_user_id`, `remarks`, `created_at` | Immutable administrative review audit trail |
| `certificates` (extended) | `batch_id`, `replacement_status`, `revoked_at`, `revocation_reason_code`, `revocation_tx_hash` | Batch linkage, replacement lineage & revocation pointers |
| `blockchain_transactions` (extended) | `batch_id`, `revocation_request_id`, partial unique index `uq_active_cert_revocation_tx` | Prevents duplicate concurrent revocation txs |

---

## 4. API Endpoint Summary

- **Bulk Issuance (`/api/batches`)**:
  - `GET /api/batches/template/{fmt}` — Download `.xlsx` / `.csv` bulk issuance templates.
  - `POST /api/batches/spreadsheet-preview` — Parse, column-map, validate & detect spreadsheet formula injection.
  - `POST /api/batches/sample-preview` — Render non-persisted sample ReportLab PDF preview (`application/pdf`).
  - `POST /api/batches/from-directory` & `POST /api/batches/from-spreadsheet` — Queue persistent batches.
  - `GET /api/batches` & `GET /api/batches/{batch_id}` — List & inspect batches and item-level progress.
  - `POST /api/batches/{batch_id}/process-now`, `retry-failed`, `cancel` — Worker execution, failed-row retry & safe cancellation.
  - `GET /api/batches/{batch_id}/zip` & `GET /api/batches/{batch_id}/reports/{kind}` — Path-safe ZIP download (with size cap) & CSV summary/failed/tx reports.
  - `POST /api/batches/{batch_id}/blockchain/prepare` & `submit-txs` — Sequential MetaMask preparation and on-chain verification.
- **Revocation Governance (`/api/revocations`)**:
  - `POST /api/revocations` — Create revocation request (routes suspended institutions to Super Admin queue).
  - `POST /api/revocations/{id}/evidence` & `GET /api/revocations/{id}/evidence` — Authorized evidence attachment & protected retrieval.
  - `GET /api/revocations` — Institution-scoped or platform-wide revocation queue.
  - `POST /api/revocations/{id}/prepare-tx` & `submit-tx` — Prepare & record active-issuer `revokeCertificate()` MetaMask transactions.
  - `POST /api/revocations/admin/{id}/under-review`, `reject`, `approve-and-execute` & `POST /api/revocations/admin/certificates/{certificate_id}/emergency` — Super Admin governance & `emergencyRevokeCertificate()` execution.
- **Analytics & Compliance Reports (`/api/analytics`)**:
  - `GET /api/analytics/institution`, `GET /api/analytics/admin`, `GET /api/analytics/employer`
  - `GET /api/analytics/reports/institution/{report_type}` & `GET /api/analytics/reports/admin/{report_type}` (`csv`, `xlsx`, `pdf`)
- **Replacement Lineage (`/api/certificates`)**:
  - `GET /api/certificates/{certificate_id}/versions`

---

## 5. Security, Failure Recovery & Persistence Policies

- **Formula Injection Protection:** Spreadsheet imports reject cells starting with `=`, `+`, `-`, `@`, `\t`, or `\r`; exported CSV/XLSX cells neutralize dangerous prefixes automatically.
- **Path Traversal & Zip Safety:** Batch ZIP downloads resolve private storage paths against `CERTIFICATE_STORAGE_ROOT`, enforce `MAX_ZIP_DOWNLOAD_MB`, and reject cross-institution downloads (`403 Forbidden`).
- **Crash & Restart Recovery:** On backend startup, `recover_interrupted_batches()` resets orphaned `PROCESSING` items back to pending and re-queues batches without duplicating already-generated `GENERATED` items.
- **Anvil State Persistence & Reset Detection:** `certichain-blockchain` persists state in `certichain_chaindata` (`/data/anvil-state.json`). Restart verification confirmed identical contract state, `deployment_block_hash`, block number (`40`), and `CERTIFICATE_REVOKED` status across container restart. If a fresh chain reset ever occurs, `inspect_blockchain_health()` detects mismatched `deployment_block_hash` and blocks misleading verification claims (`BLOCKCHAIN_RESET_DETECTED`).

---

## 6. Test Traceability Matrix

| Coverage Area | Test Case / Verification Artifact | Environment | Status |
|---|---|---|---|
| Smart contract issuance, duplicate blocking, issuer & emergency revoke, pause/role checks | `blockchain/test/CertificateRegistry.test.js` (29 tests) | Hardhat EVM | Passed (29/29) |
| Bulk XLSX/CSV templates, column mapping, formula-injection block, ZIP export & cap | `test_bulk_spreadsheet_templates_validation_formula_injection_and_zip` | PostgreSQL 16 + FastAPI | Passed |
| Partial batch failure, row retry, cancellation preserving prior certs, mid-batch suspension, restart recovery | `test_bulk_partial_failure_retry_cancel_restart_recovery_and_concurrency` | PostgreSQL 16 + FastAPI | Passed |
| Bulk on-chain prepare, sequential submission, partial failure handling, duplicate prevention | `test_bulk_blockchain_registration_partial_failure_and_duplicate_protection` | PostgreSQL 16 + Anvil | Passed |
| Active issuer revocation, suspended institution governance queue, Super Admin rejection & emergency revoke, legacy revocation, public PII privacy | `test_revocation_governance_issuer_suspended_admin_emergency_and_legacy` | PostgreSQL 16 + Anvil | Passed |
| Controlled replacement lineage, institution/admin/employer analytics isolation, CSV/XLSX/PDF exports, chain reset detection | `test_controlled_replacement_analytics_reports_and_reset_detection` | PostgreSQL 16 + Anvil | Passed |
| Phase 3–8 regression suite (Auth, Trust, Students, PDFs, Blockchain, Legacy) | `backend/tests/test_phase3..8*.py` (28 tests) | PostgreSQL 16 + Anvil | Passed (28/28) |
| Full browser E2E (8-step bulk batch -> 2x MetaMask bulk sign -> ZIP download -> issuer revoke -> student/public check -> suspend & emergency revoke -> CSV & PDF exports -> mobile `390x844` check -> zero console/401 errors) | `pw_phase9_e2e.mjs` (Chromium Playwright) | Live Full Docker Stack | Passed |
| Blockchain state persistence across Anvil container restart (`docker restart certichain-blockchain`) | Live `getCertificate` + `/api/blockchain/health` + `/api/verifications/public/CC-2026-AXF5168F-613900F5` | Live Anvil + FastAPI | Verified Identical |
