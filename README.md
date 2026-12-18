# CertiChain — Universal Blockchain-Based Certificate Verification Platform

> **One Platform. Every Certificate. Trusted Verification.**  
> B.Tech Computer Science and Engineering Final-Year Major Project

## Project Status

- **Phase 1 (Approved):** System Architecture, Database Schema, ERD, API Spec, Smart Contract Design, and Roadmap.
- **Phase 2 (Approved):** Frontend UI/UX (`frontend/`), Docker PostgreSQL setup (`docker-compose.yml`), and `.env.example`.
- **Phase 3 (Approved):** FastAPI Backend, PostgreSQL 16 + Alembic migrations, JWT Authentication with token revocation, RBAC, and Audit Logging.
- **Phase 4 (Approved):** Multi-step Institution Registration, Secure Document Management, Institutional Trust Workflow, Authorized Representative Invitations, Persistent Notifications, and Real Frontend API Integration.
- **Phase 5 (Approved):** Student Management System, Excel/CSV Import with Formula-Injection Protection & Sample `.xlsx` Template, Secure Student Account Ownership Linking, 5 ReportLab Certificate Templates (A4 Landscape & Portrait), Server-Side PDF Generation, QR Code Generation (`FRONTEND_BASE_URL`), SHA-256 Document Integrity Verification, Controlled Certificate Replacement, and Institution/Student/Super Admin Dashboard Integration.
- **Phase 6 (Approved):** Solidity `CertificateRegistry` Smart Contract (`blockchain/contracts/CertificateRegistry.sol`), OpenZeppelin `AccessControlDefaultAdminRules` 2-step governance, Hardhat v2.28.6 Node (`certichain-blockchain` on `127.0.0.1:8545`, `chainId=31337`), Deployment & Live PDF SHA-256 Interaction Scripts, 29 Automated Smart Contract Tests with Gas Reporting, Solhint + Slither Static Analysis, MetaMask Guide, and Phase 7 Integration Spec ([blockchain/README.md](blockchain/README.md), [documentation/phase7-integration-guide.md](documentation/phase7-integration-guide.md)).
- **Phase 7 (Approved):** Live FastAPI Web3.py Integration, Persistent Anvil Local Node (`certichain_chaindata` volume), Expiring Single-Use EIP-191 Wallet Ownership Verification, Super Admin On-Chain Authorization/Suspension/Reactivation, MetaMask Ethers.js Certificate Registration & Confirmation Monitoring, Database/Blockchain Reconciliation & Chain-Reset Detection, Public PDF SHA-256 Upload & QR Blockchain Verification, and Full Dashboard Integration ([documentation/phase7-integration-guide.md](documentation/phase7-integration-guide.md)).
- **Phase 8 (Approved):** Legacy Certificate Verification & Institutional Validation System — Pre-CertiChain Unmodified PDF Upload & SHA-256 Preservation, Duplicate/Cross-Institution Suspicious Hash Prevention, 8-State Institutional Review & Additional-Info Workflow, Concurrent Row-Lock Protection, Separate Digital Verification Report PDF Generation, Live On-Chain Registration of Original Legacy SHA-256 via `CertificateRegistry`, Public Legacy Origin Differentiation & Masked Privacy Disclosure, Super Admin Legacy Governance Monitor, and Logout Request Cancellation ([documentation/phase8-legacy-verification-guide.md](documentation/phase8-legacy-verification-guide.md)).
- **Phase 9 (Completed):** Bulk Certificate Issuance, Persistent Batch Processing (`FOR UPDATE SKIP LOCKED`), Bulk Blockchain Registration, Certificate Revocation Governance (Active Issuer `revokeCertificate()` + Suspended Institution Queue + Super Admin `emergencyRevokeCertificate()`), Controlled Certificate Replacement & Version History, Recharts Role Analytics, Sanitized Multi-Format Exports (CSV / Excel / PDF / ZIP), and Live Anvil Persistence Verification ([documentation/phase9-bulk-issuance-and-revocation-guide.md](documentation/phase9-bulk-issuance-and-revocation-guide.md)).
- **Phase 10:** Final Security Hardening, Production Configuration Review, and Deployment Preparation.

---

## Setup & Running Instructions (Docker Compose + WSL2)

### 1. Environment Configuration

Copy the environment templates and set strong secrets (`POSTGRES_PASSWORD`, `SECRET_KEY`, `FRONTEND_BASE_URL`):

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Key Phase 5 & Phase 9 environment variables:
- `FRONTEND_BASE_URL` — Public verification base URL encoded into generated QR codes (e.g., `http://localhost:5173` locally, or your production domain).
- `MAX_UPLOAD_SIZE_MB` — Maximum upload size for documents and spreadsheets (default `10`).
- `MAX_IMPORT_ROWS` — Maximum rows per Excel/CSV student import (default `1000`).
- `MAX_BATCH_ITEMS` — Maximum certificates permitted in a single bulk issuance batch (default `500`).
- `MAX_ZIP_DOWNLOAD_MB` — Maximum allowed batch ZIP archive size (default `100`).
- `ZIP_ARCHIVE_TTL_MINUTES` — Controlled lifetime hint for generated batch archive downloads (default `60`).
- `BATCH_WORKER_INTERVAL_SECONDS` — Polling interval for the persistent PostgreSQL batch worker (default `2`).

### 2. Start PostgreSQL 16, Backend API, and Frontend via Docker Compose

```powershell
docker compose up -d --build
docker compose ps
```

Persistent volumes (never use `docker compose down -v`):
- `certichain_pgdata` — PostgreSQL 16 database storage
- `certichain_storage` — Private non-public document & certificate PDF/QR storage (`/app/storage`)
- `certichain_frontend_nm` — Frontend Linux `node_modules`
- `certichain_blockchain_nm` — Hardhat workspace `node_modules`
- `certichain_chaindata` — Persistent Anvil blockchain state (`/data/anvil-state.json`)

### 3. Apply Database Migrations (Alembic)

```powershell
docker exec certichain-backend python -m alembic upgrade head
```

### 4. Provision Initial Super Admin (No Hardcoded Credentials)

```powershell
docker exec -it certichain-backend python -m app.core.cli --email admin@certichain.org --name "Platform Super Admin"
```

### 5. Local URLs

- **Frontend Application:** `http://localhost:5173`
- **Backend API:** `http://localhost:8000`
- **Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **Health Check:** `http://localhost:8000/health`

### 6. Run Backend Tests Against Dedicated PostgreSQL Test DB

```powershell
docker exec certichain-postgres psql -U certichain -d certichain_db -c "CREATE DATABASE certichain_test_db;"
docker exec certichain-backend python -c "import os, subprocess, sys; pw=os.environ['POSTGRES_PASSWORD']; env=os.environ.copy(); env['TEST_DATABASE_URL']=f'postgresql+psycopg://certichain:{pw}@postgres:5432/certichain_test_db'; sys.exit(subprocess.call(['python','-m','pytest','-v'], env=env))"
```

### 7. Frontend Production Build

```powershell
docker run --rm -v "${PWD}/frontend:/app" -v certichain_frontend_nm:/app/node_modules -w /app node:22-bookworm-slim npm run build
```

### 8. Persistent Local Blockchain & Smart Contract Operations (Phases 6–7)

- **Local RPC URL (Host / MetaMask)**: `http://localhost:8545` (bound strictly to `127.0.0.1:8545`, Chain ID `31337`, persisted via `anvil --state /data/anvil-state.json`)
- **Internal Docker RPC URL**: `http://blockchain:8545`

```powershell
# Compile & run Hardhat smart contract tests with gas reporting
docker run --rm -v "${PWD}/blockchain:/app" -v certichain_blockchain_nm:/app/node_modules -w /app node:22-bookworm-slim sh -c "npx hardhat compile && REPORT_GAS=true npx hardhat test"

# Deploy CertificateRegistry to the running persistent Anvil container
docker run --rm --network certichain_default -v "${PWD}/blockchain:/app" -v certichain_blockchain_nm:/app/node_modules -w /app node:22-bookworm-slim npx hardhat run scripts/deploy.js --network docker
```

See [blockchain/README.md](blockchain/README.md), [documentation/phase7-integration-guide.md](documentation/phase7-integration-guide.md), [documentation/phase8-legacy-verification-guide.md](documentation/phase8-legacy-verification-guide.md), and [documentation/phase9-bulk-issuance-and-revocation-guide.md](documentation/phase9-bulk-issuance-and-revocation-guide.md) for MetaMask setup, wallet ownership verification, transaction lifecycle, legacy credential validation, bulk issuance, revocation governance, analytics exports, and reconciliation recovery.
