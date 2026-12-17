# CertiChain — Phase 8 Legacy Certificate Verification & Institutional Validation Guide

This document details the **Phase 8** Legacy Certificate Verification and Institutional Validation System integrated across React + Vite, FastAPI, PostgreSQL 16 (Alembic revision `0005_phase8_legacy_verification`), ReportLab, and `CertificateRegistry.sol`.

---

## 1. Design Principles

1. **Zero Auto-Authentication by OCR:** Legacy pre-CertiChain certificates are never verified automatically using OCR or AI heuristics alone. Manual institutional review against official student/registrar records is mandatory.
2. **Original PDF Preservation:** Uploaded legacy certificate PDFs are validated (`%PDF-` magic signature, MIME type, `.pdf` extension, size cap), hashed byte-for-byte with SHA-256, and stored unmodified in private Docker storage (`certichain_storage`). CertiChain never edits or overlays QR codes onto a student's historical PDF.
3. **Separate Digital Verification Report:** Upon institutional approval (`INSTITUTION_VERIFIED`), CertiChain generates a standalone **Digital Verification Report PDF** + **QR PNG** referencing the preserved original PDF's SHA-256 digest and request code (`LEG-<YEAR>-<INST>-<RAND>`). After on-chain confirmation, the report regenerates with confirmed blockchain transaction metadata.
4. **Honest Public Distinction:** Public and Employer verification endpoints clearly differentiate `Legacy Certificate` (`LEGACY_INSTITUTION_VERIFIED`) from CertiChain-native credentials (`BLOCKCHAIN_ISSUED`), and distinguish `LEGACY_VERIFICATION_PENDING`, `LEGACY_VERIFICATION_REJECTED`, `INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN`, and `BLOCKCHAIN_REGISTRATION_CONFIRMED`.
5. **Governance Boundaries:** Suspended or unapproved institutions cannot review, approve, reject, or anchor legacy credentials on-chain (existing approved/anchored records remain valid). Super Admins monitor platform metrics, institution breakdowns, suspicious duplicate-hash alerts, and complete audit logs without bypassing institutional approval or modifying hashes.

---

## 2. 8-State Legacy Lifecycle & Transitions

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED: Student uploads unmodified PDF + metadata
    SUBMITTED --> UNDER_REVIEW: Institution starts review
    SUBMITTED --> ADDITIONAL_INFORMATION_REQUIRED: Institution requests clarification
    SUBMITTED --> INSTITUTION_VERIFIED: Institution approves (atomic row lock)
    SUBMITTED --> REJECTED: Institution rejects (mandatory reason)

    UNDER_REVIEW --> ADDITIONAL_INFORMATION_REQUIRED: Institution requests clarification
    UNDER_REVIEW --> INSTITUTION_VERIFIED: Institution approves
    UNDER_REVIEW --> REJECTED: Institution rejects

    ADDITIONAL_INFORMATION_REQUIRED --> UNDER_REVIEW: Student submits note / extra files
    ADDITIONAL_INFORMATION_REQUIRED --> INSTITUTION_VERIFIED: Institution approves
    ADDITIONAL_INFORMATION_REQUIRED --> REJECTED: Institution rejects

    INSTITUTION_VERIFIED --> BLOCKCHAIN_PENDING: Institution submits registerCertificate() tx
    BLOCKCHAIN_PENDING --> BLOCKCHAIN_REGISTERED: Confirmed receipt + CertificateRegistered event
    BLOCKCHAIN_PENDING --> INSTITUTION_VERIFIED: Tx reverted / failed recovery
    INSTITUTION_VERIFIED --> REVOKED: Governance revocation
    BLOCKCHAIN_REGISTERED --> REVOKED: Governance / emergency revocation
```

---

## 3. End-to-End Verification Sequence

```mermaid
sequenceDiagram
    actor Student
    participant UI as React Frontend
    participant API as FastAPI Legacy API
    participant DB as PostgreSQL 16
    actor Inst as Institution Registrar
    participant MM as MetaMask / Ethers.js
    participant SC as CertificateRegistry.sol

    Student->>UI: Upload unmodified legacy PDF & details
    UI->>API: POST /api/legacy/requests (multipart)
    API->>API: Validate %PDF- + compute exact SHA-256
    API->>DB: Save CertificateVerificationRequest + LegacyVerificationDocument + Audit
    Inst->>UI: Inspect Legacy Reviews & Ledger Comparison
    Inst->>API: POST /api/legacy/institution/requests/{id}/request-info
    Student->>API: POST /api/legacy/requests/{id}/additional-info
    Inst->>API: POST /api/legacy/institution/requests/{id}/approve (.with_for_update)
    API->>DB: Create Certificate(LEGACY_INSTITUTION_VERIFIED), QR PNG, Report PDF
    Inst->>API: POST /api/legacy/institution/requests/{id}/blockchain/prepare
    Inst->>MM: Sign registerCertificate(keccak256(LEG-...), sha256_bytes32)
    MM->>SC: Broadcast tx
    Inst->>API: POST /api/legacy/institution/requests/{id}/blockchain/submit-tx
    API->>SC: Verify receipt + CertificateRegistered event + on-chain state
    API->>DB: Promote to BLOCKCHAIN_REGISTERED + regenerate Verification Report
```

---

## 4. Database Schema Extensions (`0005_phase8_legacy_verification`)

- **Enums updated (`backend/app/models/enums.py`):**
  - `VerificationRequestStatus`: `SUBMITTED`, `UNDER_REVIEW`, `ADDITIONAL_INFORMATION_REQUIRED`, `INSTITUTION_VERIFIED`, `REJECTED`, `BLOCKCHAIN_PENDING`, `BLOCKCHAIN_REGISTERED`, `REVOKED`
  - `NotificationType`: `LEGACY_REQUEST_SUBMITTED`, `LEGACY_ADDITIONAL_INFO_REQUIRED`, `LEGACY_ADDITIONAL_INFO_SUBMITTED`, `LEGACY_INSTITUTION_VERIFIED`, `LEGACY_REQUEST_REJECTED`, `LEGACY_BLOCKCHAIN_REGISTERED`
- **Tables & Constraints (`backend/app/models/verification_request.py`):**
  - Extended `certificate_verification_requests` with unique `request_code`, `claimed_student_name`, `claimed_institution_name`, `claimed_degree_or_course`, `claimed_department`, `claimed_graduation_year`, `claimed_issue_date`, `original_certificate_number`, `certificate_type`, `uploaded_pdf_filename`, `uploaded_pdf_size_bytes`, `additional_info_request_note`, `resulting_certificate_id`, `verification_report_path`, `qr_storage_path`, `verification_url`, `blockchain_tx_hash`, `blockchain_block_number`, `blockchain_registered_at`, `suspicious_flag`, `suspicious_reason`.
  - Added partial unique indexes `uq_legacy_active_hash_per_inst` and `uq_legacy_active_orig_num_per_inst` blocking duplicate active submissions per institution while permitting controlled audit history on rejected/revoked rows.
  - Added `legacy_verification_documents` and `legacy_verification_audit_logs`.

---

## 5. Phase 8 API Endpoints (`/api/legacy` & `/api/verifications`)

| Endpoint | Role | Purpose |
|---|---|---|
| `POST /api/legacy/requests` | `STUDENT` | Rate-limited multipart legacy PDF & supporting document upload |
| `GET /api/legacy/requests/my` | `STUDENT` | List authenticated student's legacy requests |
| `GET /api/legacy/requests/{id}` | Authorized Owner / Inst / Admin | Detailed request dossier, docs, audit logs & ledger comparison |
| `POST /api/legacy/requests/{id}/additional-info` | `STUDENT` | Upload requested clarification note and files |
| `GET /api/legacy/requests/{id}/documents/{doc_id}` | Authorized Owner / Inst / Admin | Stream or download attached supporting document |
| `GET /api/legacy/requests/{id}/original-pdf` | Authorized Owner / Inst / Admin | Integrity-checked stream/download of unmodified original PDF |
| `GET /api/legacy/requests/{id}/report-pdf` | Authorized Owner / Inst / Admin | Download separate Digital Verification Report PDF |
| `GET /api/legacy/requests/{id}/qr` | Authorized Owner / Inst / Admin | Download verification QR PNG (`LEG-...` public URL) |
| `GET /api/legacy/institution/requests` | `INSTITUTION` | Searchable, filterable, paginated queue with status counts |
| `POST /api/legacy/institution/requests/{id}/review` | `INSTITUTION` | Transition `SUBMITTED -> UNDER_REVIEW` |
| `POST /api/legacy/institution/requests/{id}/request-info` | `INSTITUTION` | Transition to `ADDITIONAL_INFORMATION_REQUIRED` |
| `POST /api/legacy/institution/requests/{id}/approve` | `INSTITUTION` | Row-locked approval -> `INSTITUTION_VERIFIED` + report + QR |
| `POST /api/legacy/institution/requests/{id}/reject` | `INSTITUTION` | Transition to `REJECTED` with mandatory reason |
| `POST /api/legacy/institution/requests/{id}/blockchain/prepare` | `INSTITUTION` | Prepare `CertificateRegistry.registerCertificate` payload |
| `POST /api/legacy/institution/requests/{id}/blockchain/submit-tx` | `INSTITUTION` | Record & verify live tx -> `BLOCKCHAIN_REGISTERED` |
| `GET /api/legacy/admin/monitor` | `SUPER_ADMIN` | Global legacy KPIs, institution breakdown, alerts & audit logs |
| `GET /api/verifications/public/{code}` | Public | Live public verification covering native & legacy credentials |
| `POST /api/verifications/public/verify-pdf` | Public | In-memory SHA-256 comparison against registered hash |
