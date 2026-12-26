# CertiChain — Demonstration Guide, 5/10-Min Scripts & Portfolio Pack

---

## 1. Secure Demonstration Dataset Setup

Never hardcode reusable passwords in Git. Generate a fresh, isolated fictional dataset against the running Docker stack anytime using:

```powershell
docker cp scripts/demo/seed_demo_dataset.py certichain-backend:/tmp/seed_demo_dataset.py
docker exec certichain-backend python /tmp/seed_demo_dataset.py
docker exec certichain-backend rm -f /tmp/seed_demo_dataset.py
```

The script outputs ephemeral single-session credentials and live database/Anvil IDs covering:
- 1 Super Admin (`demo.admin.<tag>@certichain.org`)
- 1 Approved Institution (`Horizon Demo Institute of Technology`), 1 Pending Institution (`Summit Demo College`), and 1 Suspended Institution (`Beacon Demo Academy`)
- 1 Linked Student (`Ananya Demo Verma`) + 1 Employer (`Rohan Demo HR`)
- 1 Completed Bulk Batch (`BATCH-2026-...`), 1 Verified On-Chain Certificate, 1 Revoked On-Chain Certificate, 1 Pending Legacy Request, and 1 Blockchain-Anchored Legacy Request

Current seeded session snapshot (created during Phase 10 verification, tag `86BC`):
- Verified Certificate ID: `CC-2026-HDT86BC-F57DD755`
- Revoked Certificate ID: `CC-2026-HDT86BC-67E0D53A`
- Pending Legacy ID: `LEG-2018-HDT86BC-C2FFF19C`
- Anchored Legacy ID: `LEG-2017-HDT86BC-3882A07A`
- Bulk Batch Code: `BATCH-2026-HDT86BC-670F1B`

---

## 2. Five-Minute Demonstration Script (Viva / Quick Jury Walkthrough)

1. **0:00–1:00 — Problem & Landing Overview (`/`)**: Show tagline *"One Platform. Every Certificate. Trusted Verification."*, role portals, and Platform Authorization vs. Government Accreditation notice (`/terms`).
2. **1:00–2:15 — Public & Employer Verification (`/verify`)**: Enter verified code `CC-2026-HDT86BC-F57DD755` -> point out masked student name (`A**** D*** V****`), confirmed Ethereum tx hash, and upload a modified PDF (`1`-byte difference) to show live `TAMPERED` SHA-256 rejection. Look up revoked code `CC-2026-HDT86BC-67E0D53A` to show public revocation category with private reason hidden.
3. **2:15–3:30 — Institution Portal**: Sign in as Approved Institution -> show **Bulk Issuance** completed batch (`BATCH-2026-...`), download a ReportLab PDF + QR PNG, show **Revocation Governance**, and inspect **Analytics & Reports** (Recharts + sanitized CSV export).
4. **3:30–4:15 — Student Portal & Legacy Credentials**: Sign in as Student -> show verified certificate & versioned Legacy Digital Verification Reports (`v1`, `v2` preserved separately from the unmodified original legacy PDF).
5. **4:15–5:00 — Super Admin Governance & DevSecOps Health**: Sign in as Super Admin -> show **Institutional Trust**, **Platform Analytics**, and **System Health** (PostgreSQL pool, ClamAV `3.6M` signatures, Mailpit SMTP queue, and live Anvil block height).

---

## 3. Ten-Minute Deep-Dive Script (Detailed Technical Evaluation)

- **Min 0–2**: Problem statement, hybrid off-chain PII + on-chain SHA-256 architecture ([phase10-architecture-and-uml-diagrams.md](file:///c:/All%20Files/Personal/CertiChain/documentation/phase10-architecture-and-uml-diagrams.md)).
- **Min 2–4**: Institutional Trust onboarding -> Super Admin approval -> EIP-191 wallet challenge -> `authorizeInstitution()` on `CertificateRegistry.sol` -> show ClamAV EICAR upload quarantine + Mailpit email queue (`localhost:8025`).
- **Min 4–6**: Live single & bulk certificate issuance (`ReportLab`, embedded QR, SHA-256 hashing, sequential MetaMask transactions) -> Controlled replacement versioning (`v1 -> v2`).
- **Min 6–7:30**: Legacy pre-CertiChain PDF workflow (original SHA-256 preserved untouched + separate versioned Digital Verification Report PDF).
- **Min 7:30–9:00**: Suspended institution revocation governance (cannot call `revokeCertificate()` directly; Super Admin executes `emergencyRevokeCertificate()`) + TOTP MFA enrollment (`Security & MFA` tab).
- **Min 9:00–10:00**: Automated testing proof (`pytest`, 29 Hardhat tests, Slither, isolated PostgreSQL/PDF backup restoration, and 500-certificate bulk benchmark).

---

## 4. Resume, Portfolio & LinkedIn Content (Strictly Grounded)

### Resume Bullet Points (3 Concise Bullets)
- Architected **CertiChain**, a hybrid full-stack credential verification platform (`React/Vite`, `FastAPI`, `PostgreSQL 16`, `Solidity/Hardhat/Anvil`) separating private off-chain PII and ReportLab PDFs from immutable on-chain SHA-256 hashes across four RBAC roles.
- Engineered institutional trust governance, unmodified legacy certificate validation with versioned verification reports, PostgreSQL `FOR UPDATE SKIP LOCKED` bulk PDF issuance (`500` certificates in `22.15s`), and active/suspended revocation governance via OpenZeppelin `AccessControlDefaultAdminRules`.
- Hardened platform security with JWT `token_version` + single-use refresh rotation, TOTP 2FA with recovery codes, ClamAV `INSTREAM` malware quarantine, Mailpit SMTP notification queueing, multi-stage non-root Docker configs, and CI/DevSecOps workflows.

### Short Project Description
CertiChain is a full-stack blockchain-backed academic certificate issuance, bulk processing, legacy validation, and public QR/PDF SHA-256 verification platform built with React, FastAPI, PostgreSQL 16, ReportLab, ClamAV, and Solidity (`CertificateRegistry.sol`).

### Detailed Portfolio Description
Traditional credential verification relies on slow manual registrar outreach, while storing student data directly on public blockchains introduces privacy and cost barriers. CertiChain solves this via a hybrid trust architecture: educational institutions undergo multi-stage administrative onboarding and EIP-191 wallet verification before receiving on-chain issuance privileges. Finalized certificates are generated server-side as print-ready ReportLab PDFs with embedded QR codes, hashed byte-for-byte with SHA-256, and registered on Ethereum via `CertificateRegistry.sol` without exposing student PII on-chain. The platform also supports pre-CertiChain legacy credentials (preserving original PDFs unmodified alongside versioned verification reports), persistent bulk issuance batches, suspended-institution emergency revocation governance, Recharts analytics, TOTP MFA, ClamAV malware quarantine, SMTP email queues, and automated isolated backup restoration drills.

### LinkedIn Project Announcement Draft
Excited to share my B.Tech CSE Final-Year Major Project: **CertiChain — Universal Blockchain-Based Certificate Verification Platform**.

We designed a hybrid architecture combining **React + Vite + Tailwind**, **FastAPI + PostgreSQL 16**, **Solidity (`CertificateRegistry.sol`)**, **ClamAV**, and **Docker** so universities can issue verifiable PDF credentials (single or bulk batches), validate legacy certificates without altering original files, and govern revocations—while employers verify authenticity via QR code, ID, or raw PDF SHA-256 comparison with masked student privacy by default.

Key engineering takeaways included keeping PII strictly off-chain, designing crash-recoverable PostgreSQL batch workers, handling partial blockchain transaction failures cleanly, and validating isolated disaster-recovery restores against cryptographic document hashes.

### Technology Stack Summary
- **Frontend**: React 18, Vite 6, Tailwind CSS v4, React Router 7, Axios, Ethers.js v6, Recharts, Lucide React
- **Backend**: Python 3.13, FastAPI, SQLAlchemy 2, Pydantic v2, Alembic, PyJWT, bcrypt, pyotp, Cryptography (Fernet), ReportLab, QRCode, OpenPyXL, Web3.py, SlowAPI
- **Blockchain**: Solidity `0.8.24`, OpenZeppelin Contracts `5.1.0`, Hardhat, Foundry Anvil (`chainId=31337`), Sepolia config, Solhint, Slither
- **Infrastructure & DevSecOps**: PostgreSQL 16, ClamAV (`clamav-debian`), Mailpit SMTP, Multi-stage Docker + Nginx proxy, GitHub Actions CI (`pytest`, `ruff`, `pip-audit`, `npm audit`, `gitleaks`, `trivy`)

### 60-Second Interview Explanation
"CertiChain prevents academic credential forgery without exposing student personal data on public blockchains. Institutions register and get approved by a Super Admin, prove ownership of their Ethereum wallet via EIP-191 signatures, and get authorized inside our `CertificateRegistry` Solidity contract. When an institution issues single or bulk certificates, FastAPI renders a PDF with an embedded verification QR code, computes its exact SHA-256 hash, stores PII privately in PostgreSQL, and registers only the opaque ID and SHA-256 digest on-chain via MetaMask. Employers can scan the QR or upload a PDF to verify authenticity instantly—even for legacy pre-platform certificates or revoked credentials—all packaged with offline 10-language localization, Light/Dark/System themes, and PKCE Google/Microsoft OAuth authentication."
