# CertiChain — Universal Blockchain-Based Certificate Verification Platform

> **One Platform. Every Certificate. Trusted Verification.**  
> B.Tech Computer Science and Engineering Final-Year Major Project

---

## Overview

Educational institutions issue thousands of academic, degree, diploma, internship, and course-completion certificates annually, yet employer verification still relies heavily on slow manual email outreach or paper attestation. Meanwhile, storing full certificates or student personal data directly on public blockchains introduces serious privacy, correction, and gas-cost problems.

**CertiChain** implements a **hybrid verification architecture**:
- **Off-Chain Privacy & Governance (PostgreSQL 16 + FastAPI + Private Storage):** Stores institutional onboarding documents, student directories, finalized ReportLab PDFs, confidential revocation justifications, TOTP MFA settings, malware scan logs, and email delivery queues behind JWT RBAC and institution isolation.
- **On-Chain Cryptographic Integrity (Solidity `CertificateRegistry.sol` + Ethereum):** Stores only opaque Keccak-256 certificate identifiers, exact PDF SHA-256 digests, authorized institution wallet addresses, timestamps, and non-sensitive numeric revocation reason codes.

---

## Key Features Across Phases 1–15

- **Four RBAC Portals:** Super Admin Governance Console, Institution Issuance Portal, Student Credential Wallet, and Employer/Public Zero-Gas Verification Portal.
- **Institutional Trust Management:** Multi-step onboarding (`PENDING` -> `UNDER_REVIEW` -> `APPROVED` / `REJECTED` / `SUSPENDED`), authorized representatives with invite links, verification timeline, and explicit disclaimer distinguishing platform onboarding from statutory government accreditation.
- **Certificate Studio & SHA-256 Integrity:** Five customizable A4 ReportLab PDF templates with embedded QR codes, exact byte-level SHA-256 hashing (`overwrite=False`), and controlled versioned replacement (`v1 -> v2`).
- **Real Ethereum Smart Contract Integration:** Solidity `CertificateRegistry` (`OpenZeppelin AccessControlDefaultAdminRules`), single-use expiring EIP-191 MetaMask wallet verification, live transaction confirmation monitoring, and automatic chain-reset / reconciliation detection.
- **Legacy Pre-CertiChain Verification:** Preserves historical PDFs untouched without overlaying QR codes, compares against institutional ledgers, generates separate versioned **Digital Verification Reports (`v1`, `v2`, ...)**, and optionally anchors original SHA-256 hashes on-chain.
- **Bulk Issuance & Revocation Governance:** 8-step wizard, formula-injection-safe `.xlsx`/`.csv` templates, crash-recoverable PostgreSQL `FOR UPDATE SKIP LOCKED` worker (`500` PDFs in `~22s`), sequential MetaMask batch signing, path-safe batch ZIP downloads, active-issuer `revokeCertificate()`, and suspended-institution Super Admin `emergencyRevokeCertificate()`.
- **Role Analytics & Compliance Reports:** Interactive Recharts visualizations and sanitized CSV / Excel / PDF exports.
- **Security Hardening & DevSecOps (Phase 10):** BCRYPT hashing, 5-attempt lockout, JWT `token_version`, refresh token rotation & reuse detection, optional TOTP 2FA with one-time recovery codes, **ClamAV** `zINSTREAM` malware scanning & quarantine, **Mailpit/SMTP** delivery queue, structured redacted JSON logging, isolated PostgreSQL + PDF disaster recovery verification, production Docker/Nginx proxy configuration, and GitHub Actions DevSecOps pipelines.
- **Smart QR Scanner, Enhanced Results & Signed Verification Receipts (Phase 11):** On-demand Web `MediaDevices` + `jsqr` camera QR scanner & offline QR image decoder on Public Verify & Employer dashboards, strict external-URL/XSS QR sanitization, 5-step Live Verification Pipeline, high-contrast status differentiation (`VERIFIED`, `BLOCKCHAIN_REGISTRATION_CONFIRMED`, `TAMPERED`, `REVOKED`, `PENDING`, `NOT FOUND`, `VERIFICATION UNAVAILABLE`), collapsible blockchain proofs, downloadable ReportLab **Verification Receipt PDFs** (`POST /api/verifications/public/receipts`), and public HMAC-SHA256 receipt integrity validation (`/receipts/:receiptCode`) preserving historical snapshots across post-issuance revocations.
- **Offline Internationalization, RTL Layout & Multilingual Receipt PDFs (Phase 12):** Complete offline `i18next` + `@fontsource/noto-*` localization across **10 languages** (`en`, `hi`, `te`, `ta`, `kn`, `ml`, `mr`, `bn`, `gu`, `ur` with `dir="rtl"` Urdu Nastaliq support and isolated LTR cryptographic hashes), searchable `LanguageSelector` across navbar/auth/dashboards, cross-device PostgreSQL preference persistence (`0009_phase12_user_language`, `/api/users/me/preferences`), localized HTTP errors/notifications/SMTP emails, and **WeasyPrint `70.0` + HarfBuzz/Noto** multilingual & bilingual Verification Receipt PDFs while preserving canonical HMAC signatures and original certificate SHA-256 digests unchanged.
- **Theme Management, Adaptive Multilingual Typography & UI Refinement (Phase 13):** Unified **Light Mode, Dark Mode (`#0B1120` / `#162033` / `#818CF8`), and OS-Synced System Mode** via `ThemeContext`, anti-FOUC boot initialization, `ThemeSelector` (`Sun`/`Moon`/`Monitor`) across public/auth/dashboard headers, **Appearance & Language Preferences** settings card, non-destructive PostgreSQL persistence (`0010_phase13_user_theme`, `users.preferred_theme`), theme-aware Recharts analytics charts, WCAG AA verification status badges/banners, and language-specific `clamp()` typography tokens resolving Telugu hero glyph overlap across all 10 scripts.
- **Google & Microsoft OAuth 2.0 / OIDC + PKCE Social Authentication (Phase 14):** Production-compatible **Google OAuth 2.0 / OIDC** (personal & Workspace) and **Microsoft Identity Platform v2.0** (personal consumers & work/school Entra tenants) via Authorization Code Flow + `S256` PKCE (`user_oauth_identities`, `oauth_auth_states`, `oauth_pending_tickets`, Alembic `0011_phase14_oauth_identities`). Includes responsive/RTL social buttons across Login & Register (shown dynamically once server credentials are configured), dedicated Student/Employer/4-step Institution onboarding (`SUPER_ADMIN` blocked from public onboarding), explicit authenticated account linking (no auto-merge on email alone), student academic linking (`Invited` -> `Linked` with expiring single-use tokens), TOTP MFA enforcement, Connected Accounts management (`Link`, `Unlink`, `Set Local Password`, recent-auth step-up, final-method guard), and full 10-language/3-theme localization.
- **Passwordless Email OTP Authentication (Phase 15):** Allows **Continue with Email** login and registration across Gmail, Outlook, Hotmail, Yahoo, institutional, and valid RFC email domains without Google or Microsoft OAuth credentials (`0012_phase15_email_otp`, `email_otp_challenges`). Generates single-use 6-digit codes valid for `5 minutes`, `60-second` resend cooldown, max `5` attempts, keyed HMAC-SHA256 storage, redacted Mailpit/SMTP delivery logs, strict anti-enumeration, 6-digit auto-focus OTP boxes across all 10 languages/3 themes/Urdu RTL, mandatory TOTP MFA on MFA-enabled existing accounts, and clean hiding of unconfigured social buttons on public auth pages.

---

## System Architecture

```mermaid
flowchart TB
    FE["React 18 + Vite 6 + Tailwind v4 SPA + MetaMask"] -->|"REST + JWT / EIP-1193"| NX["Nginx Reverse Proxy (Prod) / Vite Dev"]
    NX --> API["FastAPI Backend + Background Workers"]
    API --> PG[("PostgreSQL 16 (Alembic 0010)")]
    API --> ST[("Private Storage Volume")]
    API --> CL["ClamAV clamd (:3310)"]
    API --> SM["Mailpit / TLS SMTP"]
    API <-->|"Web3.py RPC + Receipts"| BC[("CertificateRegistry.sol (Anvil 31337 / Sepolia 11155111)")]
```

Detailed UML diagrams (Use Case, ERD, Class, DFD Level 0/1, Sequences, Activities, Deployment, Transaction Lifecycle) live in [documentation/phase10-architecture-and-uml-diagrams.md](documentation/phase10-architecture-and-uml-diagrams.md).

---

## Technology Stack

- **Frontend:** React 18, Vite 6, Tailwind CSS v4, React Router 7, Axios, Ethers.js v6, Recharts, Lucide React, jsQR, i18next, react-i18next, `@fontsource/noto-*`
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic (`0012_phase15_email_otp`), PyJWT, bcrypt, pyotp, cryptography, ReportLab, WeasyPrint, QRCode, OpenPyXL, Web3.py, SlowAPI
- **Blockchain:** Solidity `0.8.24`, OpenZeppelin Contracts `5.1.0`, Hardhat `2.28.6`, Foundry Anvil, Solhint, Slither
- **Database & Security Infra:** PostgreSQL 16, ClamAV (`clamav/clamav-debian`), Mailpit (`axllent/mailpit`), Nginx Unprivileged, Docker Compose

---

## Quick Start (Development Docker Stack)

### 1. Configure Environment Templates

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Fill strong non-default values for `POSTGRES_PASSWORD`, `SECRET_KEY`, and optionally `ADMIN_SIGNER_PRIVATE_KEY` (development Anvil key only—never use on public networks!). See `environments/` for isolated `.env.test.example`, `.env.sepolia.example`, and `.env.production.example` templates.

### 2. Start Services & Apply Database Migrations

```powershell
docker compose up -d --build
docker exec certichain-backend python -m alembic upgrade head
```

**Local Service Endpoints:**
- **Frontend SPA:** `http://localhost:5173`
- **Public Verification & Receipt UI:** `http://localhost:5173/verify` (Certificate ID, live camera QR scanner, PDF integrity, QR image upload) and `http://localhost:5173/receipts` (public HMAC receipt validator)
- **Backend API & Swagger Docs:** `http://localhost:8000` (`/docs`, `/redoc`, `/health/live`, `/health/ready`)
- **Mailpit SMTP Web UI:** `http://localhost:8025`
- **Local Persistent Anvil RPC:** `http://127.0.0.1:8545` (`Chain ID 31337`)

### 3. Provision Initial Super Admin (CLI Only)

```powershell
docker exec -it certichain-backend python -m app.core.cli --email admin@certichain.org --name "Platform Super Admin"
```

### 4. Seed Reproducible Fictional Demo Dataset (Optional)

```powershell
docker cp scripts/demo/seed_demo_dataset.py certichain-backend:/tmp/seed_demo_dataset.py
docker exec certichain-backend python /tmp/seed_demo_dataset.py
docker exec certichain-backend rm -f /tmp/seed_demo_dataset.py
```

---

## Automated Testing, Security & Disaster Recovery

- **Backend Integration Suite (PostgreSQL `certichain_test_db` + Anvil + ClamAV + Mailpit):**
  ```powershell
  docker exec certichain-backend python -c "import os, subprocess, sys; pw=os.environ['POSTGRES_PASSWORD']; env=os.environ.copy(); env['TEST_DATABASE_URL']=f'postgresql+psycopg://certichain:{pw}@postgres:5432/certichain_test_db'; sys.exit(subprocess.call(['python','-m','pytest','-v'], env=env))"
  ```
- **Smart Contracts (`Hardhat + Solhint`):**
  ```powershell
  docker run --rm -v "${PWD}/blockchain:/app" -v certichain_blockchain_nm:/app/node_modules -w /app node:22-bookworm-slim sh -c "npx hardhat test && npm run lint:sol"
  ```
- **Frontend Production Build & Audit:**
  ```powershell
  docker exec certichain-frontend sh -c "npm run build && npm audit --omit=dev"
  ```
- **Isolated Backup & Restore Verification:**
  ```powershell
  .\scripts\backup\backup_all.ps1
  .\scripts\backup\verify_restore_isolated.ps1 -BackupDir .\backups\<stamp>
  ```
- **Production Docker Configuration:** See `docker-compose.prod.yml` and `deploy/nginx/certichain.prod.conf` (internal-only PostgreSQL/ClamAV, non-root containers, CSP/HTTPS reverse proxy).

---

## Documentation Index

- [Phase 7 Integration Guide](documentation/phase7-integration-guide.md)
- [Phase 8 Legacy Verification Guide](documentation/phase8-legacy-verification-guide.md)
- [Phase 9 Bulk Issuance, Revocation Governance & Analytics Guide](documentation/phase9-bulk-issuance-and-revocation-guide.md)
- [Phase 10 Security, Performance, Backup & Traceability Report](documentation/phase10-security-perf-traceability-report.md)
- [Phase 11 Smart QR Scanner, Verification Results & Receipt Guide](documentation/phase11-qr-scanner-and-receipts-guide.md)
- [Phase 12 Offline Internationalization & Localization Guide](documentation/phase12-internationalization-and-localization-guide.md)
- [Phase 13 Theme Management & Adaptive Multilingual Typography Guide](documentation/phase13-theme-and-adaptive-typography-guide.md)
- [Phase 14 Google & Microsoft OAuth Social Authentication Guide](documentation/phase14-social-authentication-guide.md)
- [Phase 15 Passwordless Email OTP Authentication Guide](documentation/phase15-email-otp-authentication-guide.md)
- [Phase 10 Architecture & 16 UML / Flow Diagrams](documentation/phase10-architecture-and-uml-diagrams.md)
- [Final-Year Academic Project Report Draft](documentation/phase10-academic-project-report.md)
- [20-Slide Presentation Outline](documentation/phase10-presentation-outline.md)
- [55 Project Viva Q&As](documentation/phase10-viva-qa.md)
- [Demo Scripts & Portfolio Pack](documentation/phase10-demo-and-portfolio-pack.md)
- [Manual Chrome MetaMask Testing Checklist](documentation/metamask-manual-testing-checklist.md)

---

## Security Considerations, Limitations & License Recommendation

- **Known Limitations:** Live Google and Microsoft OAuth sign-in requires configuring real project-owner OAuth credentials in `.env` per [documentation/phase14-social-authentication-guide.md](documentation/phase14-social-authentication-guide.md) (automated tests validate mocked RSA-2048 OIDC endpoints locally); production internet email OTP delivery outside local Mailpit (`localhost:8025`) requires configuring production SMTP credentials per [documentation/phase15-email-otp-authentication-guide.md](documentation/phase15-email-otp-authentication-guide.md); physical Chrome MetaMask extension confirmation popups require manual execution per [documentation/metamask-manual-testing-checklist.md](documentation/metamask-manual-testing-checklist.md); Sepolia public testnet deployment awaits explicit owner configuration; formal legal compliance (GDPR/DPDP) and third-party security certification remain outside academic project scope.
- **License Recommendation:** No license file has been applied yet without project-owner approval. For an open academic and enterprise-friendly major project, **MIT License** (or **Apache License 2.0** for explicit patent grant protection) is recommended prior to public GitHub release.
