# CertiChain — Universal Blockchain-Based Certificate Verification Platform
## B.Tech Computer Science and Engineering Final-Year Major Project Report (Draft)

- **Student Name(s):** `[PLACEHOLDER: Student Name(s) & Roll Number(s)]`
- **Project Guide:** `[PLACEHOLDER: Faculty Guide Name & Designation]`
- **Department & University:** `[PLACEHOLDER: Department of CSE, University Name]`
- **Academic Year:** `[PLACEHOLDER: 2026–2027]`

---

## 1. Abstract
Academic and professional institutions issue large volumes of degree, diploma, internship, course-completion, and achievement certificates each year. Conventional verification relies on manual email outreach or paper attestation, causing slow turnarounds and leaving employers vulnerable to forged PDFs and unauthorized credentials. **CertiChain** is a hybrid full-stack verification platform combining React, FastAPI, PostgreSQL 16, ReportLab, ClamAV, and an Ethereum-compatible Solidity smart contract (`CertificateRegistry.sol`). Private student records and finalized PDFs stay off-chain in PostgreSQL and private storage, while only opaque Keccak-256 certificate identifiers, exact PDF SHA-256 digests, issuer authorizations, and non-sensitive revocation category codes reside on-chain. CertiChain implements a four-role RBAC architecture (Super Admin, Educational Institution, Student, Employer/Public Verifier), institutional onboarding governance, bulk certificate generation with PostgreSQL `FOR UPDATE SKIP LOCKED` job persistence, pre-CertiChain legacy validation with immutable report versioning, active/suspended revocation governance, TOTP MFA, ClamAV malware quarantine, SMTP notifications, and isolated disaster-recovery verification.

## 2. Introduction
Digital credentials improve distribution speed but introduce document tampering risks when standalone PDFs lack cryptographic provenance. Storing full PDFs or personal student records directly on public blockchains is unsuitable due to privacy constraints, immutability versus correction requirements, and gas costs. CertiChain resolves this tension by anchoring immutable SHA-256 proofs on Ethereum while keeping all PII off-chain behind strict authentication, RBAC, and masked public disclosure.

## 3. Problem Statement
Manual academic verification creates bottlenecks for recruiters and universities alike. Forged transcripts, modified grade cards, spoofed university seals, and unverified third-party documents undermine hiring trust, while institutions lack unified infrastructure to manage new credentials, pre-digital legacy credentials, bulk graduations, and post-issuance revocations transparently.

## 4. Existing System
Existing verification typically follows three fragmented models: (a) manual registrar email/postal verification; (b) isolated institution-specific portals without shared cryptographic verification; or (c) experimental blockchain demos storing raw metadata or centralized mock records without PDF byte-level integrity or institutional governance.

## 5. Limitations of the Existing System
1. High verification latency (days to weeks) requiring human correspondence.
2. Inability to verify pre-platform historical certificates without physically altering or invalidating originals.
3. Lack of cryptographic proof against 1-byte PDF manipulation.
4. No standardized separation between institution suspension (halting future issuance) and validity of prior alumni certificates.

## 6. Proposed System
CertiChain implements a multi-tenant, hybrid verification architecture featuring:
1. Super Admin Institutional Trust Management & EIP-191 Wallet Authorization.
2. Five customizable server-side ReportLab PDF templates with embedded QR codes and exact SHA-256 hashing.
3. Persistent PostgreSQL bulk certificate generation (`10–500+` items) and sequential MetaMask on-chain batch registration.
4. Unmodified legacy certificate submission workflow generating separate versioned Digital Verification Reports (`v1`, `v2`, ...).
5. Zero-gas public verification via Certificate ID, QR link, or PDF SHA-256 upload with masked PII by default.
6. Active-issuer and suspended-institution emergency revocation governance plus controlled certificate replacement lineage.

## 7. Project Objectives
- Enforce institutional authorization before credential issuance without conflating platform onboarding with government accreditation.
- Preserve student privacy by keeping PII off-chain and masking student names publicly by default.
- Anchor real SHA-256 document digests on `CertificateRegistry.sol` with replay-safe EIP-191 wallet verification and confirmation monitoring.
- Support pre-CertiChain legacy validation, bulk generation, revocation governance, role analytics, TOTP MFA, ClamAV malware scanning, SMTP delivery queues, and verifiable disaster-recovery backups.

## 8. Project Scope
The implemented scope spans React + Vite SPA portals, FastAPI REST APIs (`0007_phase10_hardening`), PostgreSQL 16, Solidity `0.8.24` (`CertificateRegistry.sol`), persistent local Foundry Anvil (`chainId=31337`), Sepolia testnet deployment configuration templates, ClamAV (`clamd`), Mailpit SMTP, multi-stage production Docker/Nginx configurations, GitHub Actions CI/DevSecOps workflows, and full automated/Playwright verification.

## 9. Software & Blockchain Technology Standards Consulted
> *Note: References below reflect actual official specifications and software engineering documentation used in implementation.*
- Ethereum & Solidity `0.8.24` specification, OpenZeppelin Contracts `5.1.0` (`AccessControlDefaultAdminRules`), EIP-191 Personal Sign standard.
- OWASP Top 10 (2021) Web Application Security guidelines; RFC 6238 (TOTP MFA); NIST FIPS 180-4 (SHA-256).
- Official FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, PostgreSQL 16, React 18, Ethers.js v6, ReportLab, ClamAV, and Foundry Anvil documentation.

## 10. Feasibility Study
- **Technical Feasibility:** Verified end-to-end across Dockerized PostgreSQL 16, FastAPI (`Python 3.13`), React/Vite (`Node 22`), Anvil EVM (`chainId=31337`), ClamAV, and Mailpit on a standard 16-core/32 GB workstation.
- **Operational Feasibility:** Role-specific dashboards reduce onboarding friction for registrars while enabling zero-registration Employer lookups.
- **Economic Feasibility:** Open-source stack with zero paid external SaaS requirements; Sepolia preparation supports zero-real-ETH testnet validation prior to any L1/L2 budgeting.

## 11. Software Requirements
- Docker Engine / Docker Desktop with Docker Compose v2
- Python 3.13 (`FastAPI`, `SQLAlchemy`, `Alembic`, `Web3.py`, `ReportLab`, `pyotp`, `cryptography`, `bcrypt`, `openpyxl`, `pytest`)
- Node.js 22 LTS (`React 18`, `Vite 6`, `Tailwind CSS v4`, `Ethers.js v6`, `Recharts`, `Hardhat 2.28.6`, `Solhint`)
- PostgreSQL 16, Foundry Anvil, ClamAV (`clamav-debian`), Mailpit

## 12. Hardware Requirements
- Development / Demo Host: 64-bit CPU (4+ cores), >= 8 GB RAM (16+ GB recommended when running ClamAV + Playwright simultaneously), >= 15 GB free disk space.

## 13. System Architecture
Detailed across 13 Mermaid UML & engineering diagrams in [phase10-architecture-and-uml-diagrams.md](file:///c:/All%20Files/Personal/CertiChain/documentation/phase10-architecture-and-uml-diagrams.md), separating presentation, API, security scanning/email queues, relational persistence, private PDF storage, and Ethereum EVM state.

## 14. Technology Stack
Frontend: React 18, Vite 6, Tailwind CSS v4, React Router 7, Axios, Lucide React, Recharts, Ethers.js v6.  
Backend: Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic (`0007_phase10_hardening`), PyJWT, bcrypt, pyotp, Fernet, ReportLab, QRCode, OpenPyXL, Web3.py, SlowAPI.  
Blockchain: Solidity `0.8.24`, OpenZeppelin `5.1.0`, Hardhat, Foundry Anvil, Solhint, Slither.  
DevSecOps: ClamAV, Mailpit, PostgreSQL 16, multi-stage Docker + Nginx, GitHub Actions (`ruff`, `pip-audit`, `npm audit`, `gitleaks`, `trivy`).

## 15. Database Design
PostgreSQL 16 manages normalized entities (`users`, `refresh_tokens`, `user_mfa_recovery_codes`, `password_reset_tokens`, `institutions`, `institution_representatives`, `institution_documents`, `institution_wallets`, `wallet_ownership_challenges`, `students`, `certificates`, `certificate_issuance_batches`, `certificate_issuance_batch_items`, `certificate_revocations`, `revocation_review_history`, `certificate_verification_requests`, `legacy_verification_report_versions`, `blockchain_transactions`, `blockchain_reconciliation_records`, `file_scan_records`, `email_delivery_logs`, `audit_logs`) protected by partial unique indexes and composite query indexes.

## 16. System Modules
1. **Authentication, RBAC, MFA & Session Hardening**
2. **Institutional Trust & Representative Management**
3. **Student Directory & Sanitized Excel/CSV Import**
4. **PDF Certificate Studio, SHA-256 Hashing & QR Verification**
5. **Blockchain Registry, Wallet Verification & Reconciliation**
6. **Legacy Certificate Validation & Report Versioning**
7. **Bulk Issuance Worker & Multi-Format Analytics / Exports**
8. **Revocation Governance & Controlled Replacement**
9. **Malware Quarantine (ClamAV), SMTP Delivery & Observability**

## 17. Implementation Methodology
Incremental 10-phase agile engineering with Git checkpoints between every phase (`7b843bd` Phase 8, `7faa08b` Phase 9), live PostgreSQL 16 + Anvil integration tests after every backend milestone, and Vite + Playwright verification on every UI expansion.

## 18. Blockchain Smart Contract Design
`CertificateRegistry.sol` inherits OpenZeppelin `AccessControlDefaultAdminRules` (2-step time-delayed admin transfer) and implements `authorizeInstitution`, `suspendInstitution`, `reactivateInstitution`, `registerCertificate`, `revokeCertificate`, `emergencyRevokeCertificate`, `certificateExists`, `getCertificate`, `getCertificateStatus`, and `verifyCertificate`. Custom errors prevent unauthorized issuance, empty digests, duplicate IDs/hashes, direct revocations by suspended issuers, or duplicate revocations.

## 19. Certificate Verification Methodology
Public lookup accepts Certificate ID, QR verification URL, or raw PDF upload. When PDF bytes are supplied, the API hashes the exact file with `hashlib.sha256` and compares it against both PostgreSQL metadata and `CertificateRegistry.verifyCertificate()`, differentiating `BLOCKCHAIN_REGISTRATION_CONFIRMED`, `DOCUMENT_TAMPERED_OR_MISMATCH`, `CERTIFICATE_REVOKED`, `CERTIFICATE_SUPERSEDED`, `LEGACY_VERIFICATION_PENDING`, and `CERTIFICATE_UNREGISTERED`.

## 20. Security Implementation
Enforces bcrypt (`12` rounds), mixed-case+digit password complexity, 5-failure account lockout, JWT `token_version`, refresh token family reuse detection, optional TOTP 2FA with one-time recovery codes, live active-representative validation, ClamAV TCP `zINSTREAM` scanning + quarantine, fail-closed production enforcement, formula-injection blocks on imports/exports, path-traversal guards, redacted JSON logging, HTTP security headers, and multi-stage non-root Docker isolation.

## 21. Testing Methodology
Combined unit/integration testing via `pytest` against dedicated `certichain_test_db` (PostgreSQL 16) + live Anvil (`anvil_snapshot_isolation`), 29 Solidity tests via Hardhat/Mocha/Chai, Solhint + Slither static analysis, `ruff` + `pip-audit` + `npm audit`, isolated backup/restore checksum verification, progressive load testing (`10–500` bulk items), and Chromium Playwright E2E across roles and viewports.

## 22. Actual Test Results
- **Smart Contract Suite (`npx hardhat test`):** `29 passing`, Solhint `0 errors`, Slither `0` High/Critical flaws.
- **Backend Suite (`pytest -v`):** Executed across Phases 3–15 suites (`66 passed` on isolated `certichain_test_db` PostgreSQL 16 + live Anvil after Alembic `0001 -> 0012_phase15_email_otp`, including 10 Phase 15 passwordless Email OTP tests and 7 Phase 14 Google & Microsoft OIDC/PKCE tests using dynamic RSA-2048 JWKS fixtures), plus `ruff check app tests` (`All checks passed!`) and `pip-audit -r requirements.txt --ignore-vuln GHSA-rr9w-vmjp-9cg9` (`No known vulnerabilities found`).
- **Frontend Production Build & Security (`vite build` + `npm audit` + Trivy):** `vite build` transformed `2363` modules (`npm audit --omit=dev --audit-level=critical`: `0 vulnerabilities`), Gitleaks (`no leaks found`), and Trivy container scans on `certichain-backend:ci` and `certichain-frontend:ci` reported `0` High/Critical vulnerabilities. Playwright E2E verified Light/Dark/System themes, PostgreSQL preferences, all 10 languages, Urdu RTL, passwordless Email OTP via live Mailpit SMTP delivery, hidden unconfigured OAuth buttons on public login/register, mocked Google/Microsoft OIDC PKCE flows, Student/Employer/Institution onboarding, Student Academic Record linking (`Invited` -> `Linked`), and Connected Accounts (`Link`, `Unlink`, `Set Local Password`, final-auth-method guard). *(Live Google & Microsoft OAuth tests require configuring real project-owner credentials in `.env`.)*
- **Backup & Isolated Restoration (`verify_restore_isolated.ps1`):** `52` users, `21` institutions, `19` certificates, `28` transactions restored cleanly; **`19/19` PDFs matched SHA-256 digests**.

## 23. Performance Analysis
Measured on isolated 2-worker FastAPI + PostgreSQL 16 benchmark (`certichain_bench_db`):
- Institution Overview: `42.98ms` avg (`213.82 RPS`), CSV Export: `28.34ms` avg (`162.92 RPS`), Single PDF+QR+SHA-256 generation: `79.08ms` avg (`59.37 RPS`), Public + Chain Verification: `424.97ms` avg (`22.45 RPS`, `2/40` rate-limited bursts).
- Bulk PDF generation sustained `22.57–28.09 certs/sec` (`500` certificates completed in `22.15s`, `0` failures).

## 24. Advantages
1. Zero PII on public blockchains with masked public disclosure by default.
2. Preserves pre-CertiChain historical PDFs byte-for-byte with versioned Digital Verification Reports.
3. Resilient batch queuing & reconciliation handling network resets or partial batch txs honestly.
4. High defense-in-depth (TOTP MFA, ClamAV quarantine, secret-redacting structured logs, isolated restore drills).

## 25. Limitations
1. Each on-chain registration requires a gas transaction unless future L2/Merkle batching is introduced.
2. Physical Chrome MetaMask extension UI popups require manual browser testing outside headless Playwright EIP-1193 injection.
3. Formal legal review (GDPR/DPDP) and external penetration-test certification remain outside academic project scope.

## 26. Future Enhancements
- EVM Layer-2 rollout or optional Merkle-root batch anchoring to lower public gas fees.
- Embedded PDF.js viewer fallback and W3C Verifiable Credentials JSON-LD export.
- Multi-signature (Gnosis Safe / KMS) institutional & Super Admin governance signers.

## 27. Conclusion
CertiChain demonstrates a complete, end-to-end working blockchain credential verification platform uniting academic governance, server-side cryptographic PDF workflows, real Ethereum smart contract execution, malware defense, and reproducible disaster recovery.

## 28. References
1. FastAPI Framework Documentation — https://fastapi.tiangolo.com/
2. Ethereum Solidity `0.8.24` & OpenZeppelin Contracts `5.1.0` Documentation — https://docs.openzeppelin.com/contracts/
3. PostgreSQL 16 & SQLAlchemy 2.0 Documentation — https://www.postgresql.org/docs/16/
4. OWASP Top Ten Web Application Security Risks — https://owasp.org/www-project-top-ten/
5. Foundry Book (Anvil & Cast) & Hardhat Documentation — https://book.getfoundry.sh/
6. ClamAV & Mailpit Open-Source Documentation — https://docs.clamav.net/
