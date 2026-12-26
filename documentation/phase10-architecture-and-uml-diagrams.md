# CertiChain — Complete Architecture & UML Diagrams (Phase 10)

All 13 diagrams below reflect the implemented codebase across `frontend/`, `backend/`, `blockchain/`, PostgreSQL 16 (Alembic `0007_phase10_hardening`), ClamAV, Mailpit/SMTP, and Ethereum `CertificateRegistry.sol`.

---

## 1. System Architecture Diagram

```mermaid
flowchart TB
    subgraph Clients["Client Layer"]
        Web["React 18 + Vite 6 + Tailwind v4 SPA"]
        MM["MetaMask / EIP-1193 Wallet"]
    end

    subgraph Edge["Edge / Reverse Proxy (Prod)"]
        Nginx["Nginx Unprivileged Reverse Proxy (:8080 / TLS)"]
    end

    subgraph API["Application Layer (FastAPI + Python 3.13)"]
        Auth["Auth, Google/Microsoft OAuth 2.0 + OIDC + PKCE, RBAC & TOTP MFA"]
        Trust["Institution Trust & Representative Governance"]
        Issue["Student Directory, PDF Studio & Batch Worker"]
        Legacy["Legacy Verification & Versioned Report Engine"]
        Revoke["Revocation Governance & Compliance Analytics"]
        BCService["Web3.py Transaction, Event & Reconciliation Monitor"]
    end

    subgraph SecurityOps["Security & Async Services"]
        Clam["ClamAV clamd (:3310 INSTREAM + Quarantine)"]
        SMTP["SMTP Delivery Queue (Mailpit :1025 Dev / TLS SMTP Prod)"]
    end

    subgraph Data["Persistence & Ledger Layer"]
        PG[("PostgreSQL 16 (SQLAlchemy + Alembic 0011)")]
        Storage[("Private Storage Volume (certichain_storage)")]
        Chain[("Ethereum Node (Anvil 31337 / Sepolia 11155111)")]
    end

    subgraph ExternalIdP["External OIDC Identity Providers (Optional)"]
        Google["Google OAuth 2.0 / OIDC"]
        Microsoft["Microsoft Entra ID v2.0"]
    end

    Web -->|"REST + Bearer JWT"| Nginx
    Web -->|"OAuth Redirect / PKCE"| Google
    Web -->|"OAuth Redirect / PKCE"| Microsoft
    Web -->|"EIP-1193 Sign / SendTx"| MM
    Nginx --> API
    Auth <-->|"Token Exchange & JWKS Verify"| Google
    Auth <-->|"Token Exchange & JWKS Verify"| Microsoft
    MM -->|"Signed JSON-RPC Tx"| Chain
    API --> PG
    API --> Storage
    API -->|"TCP zINSTREAM"| Clam
    API -->|"SMTP / StartTLS"| SMTP
    BCService -->|"Web3 JSON-RPC + Receipts"| Chain
```

---

## 2. Use Case Diagram

```mermaid
flowchart LR
    Admin["Actor: Super Admin"]
    Inst["Actor: Institution Registrar / Rep"]
    Stu["Actor: Student"]
    Emp["Actor: Employer / Public Verifier"]

    UC1(["Approve / Suspend / Reactivate Institution"])
    UC2(["Authorize Institution Wallet On-Chain"])
    UC3(["Execute Emergency Revocation & Monitor Health"])
    UC4(["Manage Students & Excel/CSV Imports"])
    UC5(["Generate PDFs, Bulk Batches & Register On-Chain"])
    UC6(["Review Legacy Requests & Initiate Revocations"])
    UC7(["Link Academic Record & Download Credentials"])
    UC8(["Submit Unmodified Legacy Certificate PDF"])
    UC9(["Verify by ID, QR Link, or PDF SHA-256 Upload"])
    UC10(["Enroll TOTP 2FA & Manage Sessions"])

    Admin --> UC1
    Admin --> UC2
    Admin --> UC3
    Admin --> UC10
    Inst --> UC4
    Inst --> UC5
    Inst --> UC6
    Inst --> UC10
    Stu --> UC7
    Stu --> UC8
    Stu --> UC10
    Emp --> UC9
    Emp -.->|"Optional Account"| UC10
```

---

## 3. Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    USERS ||--o| INSTITUTIONS : "owns"
    USERS ||--o{ USER_MFA_RECOVERY_CODES : "has"
    USERS ||--o{ REFRESH_TOKENS : "holds"
    USERS ||--o{ PASSWORD_RESET_TOKENS : "requests"
    USERS ||--o{ USER_OAUTH_IDENTITIES : "links_external_idp"
    USERS ||--o{ OAUTH_AUTH_STATES : "initiates_pkce_state"
    USERS ||--o{ OAUTH_PENDING_TICKETS : "exchanges_ticket"
    INSTITUTIONS ||--o{ INSTITUTION_REPRESENTATIVES : "authorizes"
    INSTITUTIONS ||--o{ INSTITUTION_DOCUMENTS : "uploads"
    INSTITUTIONS ||--o{ INSTITUTION_WALLETS : "verifies"
    INSTITUTIONS ||--o{ STUDENTS : "enrolls"
    INSTITUTIONS ||--o{ CERTIFICATE_ISSUANCE_BATCHES : "queues"
    STUDENTS ||--o{ CERTIFICATES : "receives"
    CERTIFICATE_ISSUANCE_BATCHES ||--o{ CERTIFICATE_ISSUANCE_BATCH_ITEMS : "contains"
    CERTIFICATES ||--o{ CERTIFICATE_REVOCATIONS : "undergoes"
    CERTIFICATES ||--o{ BLOCKCHAIN_TRANSACTIONS : "tracks"
    STUDENTS ||--o{ CERTIFICATE_VERIFICATION_REQUESTS : "submits_legacy"
    CERTIFICATE_VERIFICATION_REQUESTS ||--o{ LEGACY_VERIFICATION_REPORT_VERSIONS : "preserves"
    INSTITUTIONS ||--o{ FILE_SCAN_RECORDS : "audits_scans"
```

---

## 4. Class Diagram (Core Domain Models)

```mermaid
classDiagram
    class User {
        +UUID id
        +String email
        +String password_hash?
        +UserRole role
        +String preferred_language
        +String preferred_theme
        +Int token_version
        +Int failed_login_attempts
        +Bool totp_enabled
    }
    class UserOAuthIdentity {
        +UUID id
        +UUID user_id
        +String provider
        +String provider_issuer
        +String provider_subject
        +String provider_email?
        +Bool email_verified
        +String profile_picture_url?
        +DateTime last_login_at?
    }
    class OAuthAuthState {
        +UUID id
        +String state_hash
        +String provider
        +String flow_type
        +DateTime expires_at
        +DateTime consumed_at?
    }
    class OAuthPendingTicket {
        +UUID id
        +String ticket_hash
        +String ticket_type
        +String provider
        +DateTime expires_at
        +DateTime consumed_at?
    }
    class Institution {
        +UUID id
        +String institution_code
        +InstitutionStatus status
        +Bool can_issue_certificates
        +Bool blockchain_authorized
        +String wallet_address
    }
    class Certificate {
        +UUID id
        +String certificate_code
        +String document_hash_sha256
        +CertificateStatus status
        +Int version
        +Bool is_superseded
        +Bool on_chain_anchored
        +String blockchain_tx_hash
    }
    class CertificateIssuanceBatch {
        +UUID id
        +String batch_code
        +BatchProcessingStatus status
        +Int total_records
        +Int successful_records
        +Int failed_records
    }
    class CertificateRevocation {
        +UUID id
        +String request_code
        +RevocationReasonCode reason_code
        +RevocationRequestStatus request_status
        +Bool requires_admin_approval
    }
    class LegacyVerificationRequest {
        +UUID id
        +String request_code
        +String uploaded_pdf_hash_sha256
        +VerificationRequestStatus status
        +UUID resulting_certificate_id
    }

    Institution "1" --> "0..*" Certificate : issues
    CertificateIssuanceBatch "1" --> "1..*" Certificate : generates
    Certificate "1" --> "0..*" CertificateRevocation : governed_by
    User "1" --> "0..1" Institution : manages
    User "1" --> "0..*" LegacyVerificationRequest : submits
    User "1" --> "0..2" UserOAuthIdentity : links
    User "1" --> "0..*" OAuthAuthState : initiates
    User "1" --> "0..*" OAuthPendingTicket : exchanges
```

---

## 5. Data Flow Diagram — Level 0 (Context DFD)

```mermaid
flowchart LR
    SA["Super Admin"] -->|"Approvals, Health & Emergency Governance"| CC(("CertiChain Platform"))
    INST["Educational Institution"] -->|"Docs, Students, Bulk Batches & Signed Txs"| CC
    STU["Student"] -->|"Link Requests & Legacy PDFs"| CC
    PUB["Employer / Public Verifier"] -->|"Certificate ID, QR URL, or PDF File"| CC

    CC -->|"Trust Decisions & Audit Telemetry"| SA
    CC -->|"Generated PDFs, ZIPs, Analytics & Receipts"| INST
    CC -->|"Signed PDFs, QRs & Legacy Reports"| STU
    CC -->|"Authentic / Tampered / Revoked / Superseded Result"| PUB
    CC <-->|"SHA-256 Anchors, Status & Events"| BC[("CertificateRegistry Smart Contract")]
```

---

## 6. Data Flow Diagram — Level 1

```mermaid
flowchart TD
    U["Authenticated / Public User"] --> P1(("1.0 Auth, MFA & RBAC"))
    P1 -->|"Verified Principal"| P2(("2.0 Onboarding & ClamAV Scan"))
    P2 -->|"Scanned Artifacts"| D1[("Private Storage Volume")]
    P2 -->|"Institution & Doc Rows"| D2[("PostgreSQL 16")]

    P1 --> P3(("3.0 Student & Batch PDF Engine"))
    P3 -->|"PDF + QR Bytes + SHA-256"| D1
    P3 -->|"Metadata + Worker Queue"| D2

    P3 --> P4(("4.0 Blockchain Sync & Tx Monitor"))
    P4 <-->|"RPC Calls, Tx Receipts & Events"| D3[("Ethereum CertificateRegistry")]
    P4 -->|"Tx Lifecycle & Alerts"| D2

    U -->|"Lookup / Upload PDF"| P5(("5.0 Public & Employer Verification"))
    P5 -->|"Compare Off-Chain Meta vs On-Chain State"| D2
    P5 -->|"Read-Only verifyCertificate()"| D3
```

---

## 7. Certificate Issuance Sequence Diagram

```mermaid
sequenceDiagram
    actor Registrar
    participant UI as React Certificate Studio / Batch Wizard
    participant API as FastAPI Issuance Service
    participant DB as PostgreSQL 16
    participant RL as ReportLab + QR + hashlib
    participant MM as MetaMask (Ethers.js)
    participant SC as CertificateRegistry.sol

    Registrar->>UI: Create draft or queue batch
    UI->>API: POST /api/certificates or /api/batches/from-directory
    API->>DB: Verify institution APPROVED & unique constraint
    API->>RL: Render PDF + embed verification URL QR PNG
    RL-->>API: Immutable PDF bytes + exact SHA-256
    API->>DB: Persist PDF path + SHA-256 (GENERATED)
    Registrar->>UI: Initiate Blockchain Registration
    UI->>API: POST /api/blockchain/certificates/{id}/prepare
    API-->>UI: Keccak-256 certId, SHA-256 bytes32, ABI
    UI->>MM: sign & send registerCertificate(certId, docHash)
    MM->>SC: Execute transaction
    SC-->>MM: Confirmed txHash + CertificateRegistered event
    UI->>API: POST /api/blockchain/certificates/{id}/submit-tx
    API->>SC: Verify receipt, event & getCertificate()
    API->>DB: Update status = BLOCKCHAIN_REGISTERED + Audit + Email
```

---

## 8. Certificate Verification Sequence Diagram

```mermaid
sequenceDiagram
    actor Verifier as Employer / Public Verifier
    participant UI as PublicVerifyPage
    participant API as FastAPI Public Verify API
    participant DB as PostgreSQL 16
    participant SC as CertificateRegistry.sol

    Verifier->>UI: Enter Certificate ID, scan QR, or upload PDF
    UI->>API: GET /api/verifications/public/{code} or POST /verify-pdf
    API->>API: If PDF uploaded, compute exact SHA-256 bytes digest
    API->>DB: Fetch metadata & check deployment health
    API->>SC: Call getCertificate(keccak256(code)) + verifyCertificate()
    SC-->>API: On-chain existence, stored SHA-256, issuer, revoked state
    API->>API: Classify VERIFIED / TAMPERED / REVOKED / SUPERSEDED / UNREGISTERED
    API->>DB: Save VerificationHistory (masked student initials only)
    API-->>UI: Verification result + privacy notice (zero PII leaked)
```

---

## 9. Institution Approval Activity Diagram

```mermaid
flowchart TD
    S(["Institution Submits Registration"]) --> Clam{"ClamAV Document Scan Clean?"}
    Clam -- "Infected" --> Quar["Quarantine File & Reject 422"]
    Clam -- "Clean / Allowed" --> Pend["Status = PENDING"]
    Pend --> AdminRev["Super Admin Inspects Dossier"]
    AdminRev --> Choice{"Admin Decision"}
    Choice -- "Request Correction" --> UnderRev["Status = UNDER_REVIEW + Email Notification"]
    Choice -- "Reject" --> Rej["Status = REJECTED + Mandatory Remarks"]
    Rej --> Resub["Institution Corrects & Resubmits"] --> Pend
    Choice -- "Approve" --> App["Status = APPROVED (can_issue=true)"]
    App --> Wallet["Institution Verifies Wallet via EIP-191 Challenge"]
    Wallet --> OnChain["Super Admin Calls authorizeInstitution(wallet)"]
    OnChain --> Ready(["Eligible for On-Chain Certificate Issuance"])
```

---

## 10. Legacy Certificate Verification Activity Diagram

```mermaid
flowchart TD
    A(["Student Uploads Unmodified Legacy PDF"]) --> Scan["ClamAV Scan + Exact SHA-256 Hash"]
    Scan --> Dup{"Duplicate Hash or Cert#?"}
    Dup -- "Yes" --> Block["Reject 409 Conflict"]
    Dup -- "No" --> Sub["Status = SUBMITTED (Original PDF Untouched)"]
    Sub --> Rev["Approved Institution Reviews vs Student Ledger"]
    Rev --> Dec{"Decision"}
    Dec -- "Needs Info" --> Info["ADDITIONAL_INFORMATION_REQUIRED"]
    Info --> Sub2["Student Submits Extra Files"] --> Rev
    Dec -- "Reject" --> Rej["REJECTED + Mandatory Reason"]
    Dec -- "Approve" --> Ver["INSTITUTION_VERIFIED + Generate Report v1"]
    Ver --> Chain["Optional Register Original SHA-256 On-Chain"]
    Chain --> Reg["BLOCKCHAIN_REGISTERED + Preserve Report v2 (v1 Kept)"]
```

---

## 11. Certificate Revocation Sequence Diagram

```mermaid
sequenceDiagram
    actor Inst as Institution Registrar
    actor Admin as Super Admin
    participant API as FastAPI /api/revocations
    participant DB as PostgreSQL 16
    participant SC as CertificateRegistry.sol

    Inst->>API: POST /api/revocations (certificate_id, reason_code 1-6, private reason)
    alt Institution is APPROVED & Active
        API->>DB: Save private reason + status AWAITING_SIGNATURE
        Inst->>API: POST /{id}/prepare-tx -> MetaMask sign revokeCertificate(certId, code)
        API->>SC: Verify CertificateRevoked event & block receipt
        API->>DB: Mark Certificate = REVOKED + Audit + Email
    else Institution is SUSPENDED
        API->>DB: Route to status = PENDING_ADMIN_APPROVAL
        Admin->>API: POST /admin/{id}/approve-and-execute (mandatory remarks)
        API->>SC: Admin signer executes emergencyRevokeCertificate(certId, code)
        SC-->>API: Confirmed EmergencyCertificateRevoked event
        API->>DB: Mark Certificate & Revocation = REVOKED (Private reason never public)
    end
```

---

## 12. Deployment Diagram

```mermaid
flowchart TB
    subgraph DevStack["Local Development Docker Compose"]
        D_FE["certichain-frontend (Vite :5173)"]
        D_BE["certichain-backend (Uvicorn :8000)"]
        D_PG[("certichain-postgres (:5432, certichain_pgdata)")]
        D_BC["certichain-blockchain (Anvil :8545, certichain_chaindata)"]
        D_CL["certichain-clamav (:3310, certichain_clamav_db)"]
        D_MP["certichain-mailpit (SMTP :1025 / UI :8025)"]
    end

    subgraph ProdStack["Production Docker Compose (docker-compose.prod.yml)"]
        P_NX["proxy (Nginx Unprivileged + CSP/TLS :80 -> :8080)"]
        P_BE["backend (Multi-stage non-root UID 10001 + Healthchecks)"]
        P_PG[("postgres (Internal Network Only — No Host Ports)")]
        P_CL["clamav (Fail-Closed Internal Network Only)"]
        P_EXT["External SMTP (TLS) & Ethereum / Sepolia RPC"]
        P_NX --> P_BE
        P_BE --> P_PG
        P_BE --> P_CL
        P_BE --> P_EXT
    end
```

---

## 13. Blockchain Transaction Lifecycle Diagram

```mermaid
stateDiagram-v2
    [*] --> NOT_SUBMITTED: Prepared payload generated
    AWAITING_SIGNATURE --> SUBMITTED: Client broadcasts txHash
    SUBMITTED --> CONFIRMING: Receipt observed (awaiting confirmations)
    CONFIRMING --> CONFIRMED: Required confirmations + Expected Event + On-chain Check
    SUBMITTED --> CONFIRMED: Instant confirmation when REQUIRED_CONFIRMATIONS=1
    SUBMITTED --> FAILED: Reverted / Execution error
    CONFIRMING --> FAILED: Reverted
    CONFIRMING --> RECONCILIATION_REQUIRED: Receipt/Contract/Chain-reset anomaly
    FAILED --> AWAITING_SIGNATURE: Controlled operator retry after chain check
```

---

## 14. Phase 12 & 13 Internationalization, Theme Persistence & Adaptive Typography Architecture

- **100% Offline Frontend (`i18next` + `@fontsource/noto-*`):** Supports 10 languages (`en`, `hi`, `te`, `ta`, `kn`, `ml`, `mr`, `bn`, `gu`, and RTL `ur`) across 5 namespaces (`common`, `public`, `auth`, `verify`, `dashboards`) using local browser `localStorage` (`certichain_lang`) synchronized with PostgreSQL `users.preferred_language` (`0009_phase12_user_language`), paired with per-language CSS `clamp()` hero/heading sizing and generous line heights to avoid glyph clipping on Indic and Urdu Nastaliq scripts.
- **Global Theme Management (`ThemeContext` + `users.preferred_theme`):** Supports `light`, `dark`, and OS-synced `system` modes via anti-FOUC inline pre-paint boot initialization, CSS custom properties (`#0B1120` dark canvas, `#162033` cards, `#818CF8` accent), non-destructive PostgreSQL persistence (`0010_phase13_user_theme`), theme-aware Recharts palettes, and preserved Light/Dark WCAG AA status contrast.
- **WeasyPrint Multilingual & Bilingual Receipts:** Non-English and bilingual Verification Receipt PDFs route to `WeasyPrint 70.0` with Pango/HarfBuzz and `fonts-noto-core`, rendering regional Indic ligatures and `dir="rtl"` Urdu while validating against the canonical English HMAC-SHA256 snapshot untouched.

---

## 15. Phase 14 Google & Microsoft OAuth 2.0 / OIDC + PKCE Authentication Flow Diagrams

### 15.1 Social Sign-In, New User Onboarding & Returning User Flow

```mermaid
sequenceDiagram
    actor User
    participant SPA as React Login / Register UI
    participant API as FastAPI /api/auth/oauth
    participant DB as PostgreSQL 16 (0011)
    participant IdP as Google / Microsoft OIDC

    User->>SPA: Click Continue with Google / Microsoft
    SPA->>API: POST /api/auth/oauth/{provider}/start
    API->>DB: Store hashed state, nonce, encrypted PKCE verifier, CSRF cookie
    API-->>SPA: authorization_url (PKCE S256)
    SPA->>IdP: Browser redirect to provider login & consent
    IdP-->>API: GET /api/auth/oauth/{provider}/callback?code=...&state=...
    API->>DB: Atomically validate & consume OAuthAuthState + CSRF cookie
    API->>IdP: POST token endpoint (code + code_verifier + client_secret)
    IdP-->>API: id_token (RS256)
    API->>IdP: Fetch JWKS & verify signature, iss, aud, exp, nonce
    API->>DB: Lookup UserOAuthIdentity by (provider, issuer, subject)
    alt Returning User Found
        alt User has TOTP MFA Enabled
            API->>DB: Create single-use mfa_challenge ticket
            API-->>SPA: 302 /oauth/callback#ticket=...&flow=mfa
            SPA->>API: POST /api/auth/oauth/exchange -> mfa-verify (OTP/recovery)
        else Standard Returning User
            API->>DB: Create single-use session_exchange ticket
            API-->>SPA: 302 /oauth/callback#ticket=...&flow=login
            SPA->>API: POST /api/auth/oauth/exchange
        end
        API-->>SPA: CertiChain JWT (auth_time, auth_method) + Refresh Token
    else New External Identity
        alt Email Unverified or Already Registered Locally
            API-->>SPA: 302 /oauth/callback#error=oauth_existing_account_link_required
        else Eligible for Onboarding
            API->>DB: Create single-use onboarding ticket (no User row yet)
            API-->>SPA: 302 /oauth/callback#ticket=...&flow=onboarding
            SPA->>User: Role Selection (Student/Employer/Institution) + Terms & Privacy
            User->>SPA: Complete Onboarding Form
            SPA->>API: POST /api/auth/oauth/onboarding/complete (or /institution)
            API->>DB: Create User (password_hash=NULL) + UserOAuthIdentity + Audit
            API-->>SPA: CertiChain JWT + Refresh Token -> Dashboard
        end
    end
```

### 15.2 Authenticated Account Linking & Unlinking Flow

```mermaid
sequenceDiagram
    actor User
    participant Settings as Connected Accounts Card
    participant API as FastAPI Auth & OAuth API
    participant DB as PostgreSQL 16

    User->>Settings: Click Connect Google / Microsoft
    Settings->>API: POST /api/auth/oauth/{provider}/link/start (Bearer JWT)
    alt Recent auth_time Expired
        API-->>Settings: 403 RECENT_AUTH_REQUIRED
        Settings->>User: Prompt Password+MFA or OAuth Re-verification
        User->>Settings: Confirm Identity
        Settings->>API: POST /api/auth/reauthenticate
        API-->>Settings: Fresh JWT with updated auth_time
    end
    API-->>Settings: authorization_url (flow_type=link bound to user_id)
    Note over Settings,API: Provider callback validates identity uniqueness and saves UserOAuthIdentity
    User->>Settings: Click Disconnect Provider
    Settings->>API: DELETE /api/auth/oauth/{provider}
    API->>DB: Verify recent_auth_valid and auth_methods_count > 1
    API-->>Settings: Updated connections list (or 400 CANNOT_REMOVE_LAST_AUTH_METHOD)
```

---

## 16. Phase 15 Passwordless Email OTP Authentication Architecture

- **Non-Destructive Migration (`0012_phase15_email_otp`):** Adds `email_otp_challenges` (`otp_hash` HMAC-SHA256 keyed by `EMAIL_OTP_PEPPER` / `SECRET_KEY` + per-challenge salt, `max_attempts=5`, 5-minute `expires_at`, 60-second `resend_available_at`, atomic `consumed_at` / `invalidated_at`).
- **UI Behavior:** Public `/login` and `/register` display **Continue with Email** (with 6-digit auto-focus boxes, resend cooldown, **Change email**, 10 languages, Light/Dark/System themes, and Urdu RTL) and automatically hide unconfigured Google/Microsoft buttons.

```mermaid
sequenceDiagram
    actor User
    participant SPA as Continue with Email UI
    participant API as /api/auth/email-otp
    participant DB as PostgreSQL (0012)
    participant SMTP as Mailpit / Prod SMTP

    User->>SPA: Enter email & request 6-digit code
    SPA->>API: POST /api/auth/email-otp/request
    API->>DB: Enforce 60s cooldown, save keyed HMAC hash (5m TTL)
    API->>SMTP: Send OTP email & scrub log body
    API-->>SPA: Generic response (no email enumeration)
    User->>SPA: Type/paste 6-digit code
    SPA->>API: POST /api/auth/email-otp/verify
    API->>DB: Verify constant-time HMAC (<= 5 attempts) & mark consumed
    alt New Email Address
        API-->>SPA: onboarding_ticket -> Student/Employer/Institution setup
    else Existing Account + TOTP MFA Enabled
        API-->>SPA: mfa_ticket -> POST /api/auth/email-otp/mfa-verify
    else Existing Account
        API-->>SPA: JWT + Refresh Token -> Dashboard
    end
```
