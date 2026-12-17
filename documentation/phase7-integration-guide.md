# CertiChain — Phase 7 Live Blockchain Architecture, Integration & Verification Guide

This document describes the live Phase 7 integration connecting React + Ethers.js, FastAPI + Web3.py, PostgreSQL 16, ReportLab/SHA-256/QR generation, and `CertificateRegistry.sol` running on a persistent Anvil local Ethereum-compatible node (`chainId = 31337`).

---

## 1. End-to-End Architecture

- **Persistent EVM Development Node (`certichain-blockchain`)**:
  - Uses Foundry `anvil` (`ghcr.io/foundry-rs/foundry:latest`) configured with `--state /data/anvil-state.json --state-interval 2` backed by Docker volume `certichain_chaindata`.
  - Exposes JSON-RPC strictly on `127.0.0.1:8545` (host / MetaMask) and internally at `http://blockchain:8545` for `certichain-backend`.
  - Preserves existing Hardhat compilation, linting, deployment scripts, and Mocha/Chai test suite in `blockchain/` (`--network docker` / `--network localhost`).
- **Backend Blockchain Layer (`backend/app/services/`)**:
  - [blockchain_client.py](file:///C:/All%20Files/Personal/CertiChain/backend/app/services/blockchain_client.py): Dynamic ABI/address loading (`latest.json`, `CertificateRegistry.abi.json`), EIP-191 signature recovery (`eth_account`), deterministic `keccak256(certificate_code)` encoding, SHA-256 `bytes32` pass-through, RPC health & deployment continuity verification (`deploymentBlockHash` + runtime bytecode check).
  - [blockchain_tx_service.py](file:///C:/All%20Files/Personal/CertiChain/backend/app/services/blockchain_tx_service.py): Expiring single-use wallet challenges, Super Admin blockchain governance actions, certificate tx preparation & submission, confirmation polling, and restart-safe background monitoring loop.
  - [reconciliation_service.py](file:///C:/All%20Files/Personal/CertiChain/backend/app/services/reconciliation_service.py): Detects chain resets, missing bytecode, Phase 6 demo drift / DB-behind-chain, hash mismatches, issuer mismatches, and on-chain revocations.
  - [public_verify_service.py](file:///C:/All%20Files/Personal/CertiChain/backend/app/services/public_verify_service.py): Live ID, QR URL, and in-memory PDF SHA-256 verification against the smart contract.

---

## 2. Workflows (Mermaid Sequence Diagrams)

### 2.1 Wallet Ownership Verification & Admin Blockchain Authorization

```mermaid
sequenceDiagram
    actor Inst as Institution Rep
    participant MM as MetaMask / EIP-1193
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    actor Admin as Super Admin
    participant SC as CertificateRegistry.sol

    Inst->>API: POST /api/blockchain/wallet/challenge (wallet_address)
    API->>DB: Store expiring single-use nonce challenge
    API-->>Inst: challenge_id + EIP-191 challenge_message
    Inst->>MM: personal_sign(challenge_message)
    MM-->>Inst: EIP-191 signature
    Inst->>API: POST /api/blockchain/wallet/verify (challenge_id, signature)
    API->>API: Account.recover_message == wallet_address
    API->>DB: Consume challenge + set wallet_verified=true
    Admin->>API: POST /api/blockchain/admin/institutions/{id}/authorize
    API->>SC: authorizeInstitution(wallet_address)
    SC-->>API: Mined receipt + InstitutionAuthorized event
    API->>DB: Update blockchain_authorized=true & BlockchainTransaction=CONFIRMED
```

### 2.2 Live Certificate Issuance & On-Chain Confirmation

```mermaid
sequenceDiagram
    actor Inst as Approved Institution (Authorized Wallet)
    participant API as FastAPI + Web3.py
    participant PDF as ReportLab + QR + SHA-256
    participant MM as MetaMask / Ethers.js
    participant SC as CertificateRegistry.sol
    participant DB as PostgreSQL

    Inst->>API: Create & Finalize Certificate (PDF + QR)
    API->>PDF: Render final PDF with QR URL & compute exact SHA-256
    API->>DB: Store Certificate (status = PENDING_BLOCKCHAIN_REGISTRATION)
    Inst->>API: POST /api/blockchain/certificates/{id}/prepare
    API->>SC: Check isInstitutionAuthorized & !certificateExists & estimateGas
    API-->>Inst: on_chain_certificate_id (keccak256) + documentHash (SHA-256) + ABI
    Inst->>MM: contract.registerCertificate(certId, docHash)
    MM->>SC: Broadcast signed transaction
    SC-->>MM: tx_hash
    Inst->>API: POST /api/blockchain/certificates/{id}/submit-tx (tx_hash, sender)
    API->>DB: Create BlockchainTransaction (status = SUBMITTED)
    API->>SC: Poll getTransactionReceipt + decode CertificateRegistered + read getCertificate
    SC-->>API: Confirmed receipt (confirmations >= REQUIRED_CONFIRMATIONS)
    API->>DB: Promote Certificate -> BLOCKCHAIN_REGISTERED & notify student
```

### 2.3 Public QR & Uploaded PDF Verification

```mermaid
sequenceDiagram
    actor Verifier as Employer / Public Verifier
    participant UI as Public Verify UI
    participant API as FastAPI Verify Endpoint
    participant DB as PostgreSQL
    participant SC as CertificateRegistry.sol

    alt ID or QR Lookup
        Verifier->>UI: Open /verify/{code} or enter Certificate ID
        UI->>API: GET /api/verifications/public/{code}
    else PDF Integrity Check
        Verifier->>UI: Upload .pdf (+ optional Certificate ID)
        UI->>API: POST /api/verifications/public/verify-pdf
        API->>API: Validate extension, MIME, %PDF-, compute SHA-256 in memory
    end
    API->>DB: Fetch certificate & deployment identity
    API->>SC: Inspect health/blockHash + verifyCertificate(certId, hash)
    SC-->>API: exists, hashMatches, isRevoked, issuer
    API-->>UI: Clear status + tx telemetry + masked student name
```

---

## 3. API Endpoint Reference (Phase 7 Additions)

- `GET /api/blockchain/health` — Public-safe RPC, chain ID, bytecode, and deployment continuity status.
- `GET /api/blockchain/config` — Active contract address, chain ID, network name, and ABI.
- `POST /api/blockchain/wallet/challenge` — Issue single-use expiring wallet ownership challenge (`INSTITUTION`).
- `POST /api/blockchain/wallet/verify` — Verify EIP-191 signature, prevent replay, and bind wallet (`INSTITUTION`).
- `GET /api/blockchain/wallet/history` — List institution's verified and rotated wallets (`INSTITUTION`).
- `POST /api/blockchain/certificates/{id}/prepare` — Validate approval/wallet/chain readiness & return payload (`INSTITUTION`).
- `POST /api/blockchain/certificates/{id}/submit-tx` — Validate sender/contract & persist/poll transaction (`INSTITUTION`).
- `GET /api/blockchain/transactions` & `GET /api/blockchain/transactions/{tx_id}` — Role-isolated transaction views.
- `POST /api/blockchain/transactions/{tx_id}/refresh` — Trigger confirmation poll for a pending tx.
- `GET /api/blockchain/admin/health` — Detailed health + admin signer status + open reconciliation count (`SUPER_ADMIN`).
- `POST /api/blockchain/admin/institutions/{id}/{authorize|suspend|reactivate}` — Execute/confirm admin contract tx (`SUPER_ADMIN`).
- `POST /api/blockchain/admin/reconcile`, `GET /api/blockchain/admin/reconciliations`, `POST /api/blockchain/admin/reconciliations/{id}/resolve` — Reconciliation workflow (`SUPER_ADMIN`).
- `POST /api/blockchain/admin/monitor-tick` — Trigger pending transaction sweep (`SUPER_ADMIN`).
- `GET /api/verifications/public/{code}` & `POST /api/verifications/public/verify-pdf` — Public zero-gas verification (rate-limited).
- `GET /api/verifications/employer/history` — Non-sensitive verification history for authenticated employers.

---

## 4. Database & Blockchain Reconciliation and Reset Recovery

- **Deployment Continuity Guard**: FastAPI persists `(chain_id, contract_address, deployment_block_hash)` in `blockchain_deployments` and verifies BOTH live contract bytecode (`eth_getCode != 0x`) and `eth_getBlock(deploymentBlockNumber).hash == deploymentBlockHash` on health and verification checks.
- **Chain Reset Recovery**: If local chain data (`certichain_chaindata`) is intentionally purged or replaced by a different chain history, `inspect_blockchain_health` flags `chain_reset_detected = true` and opens a `CHAIN_RESET_OR_STALE_DEPLOYMENT` record. Public verification returns `VERIFICATION_REQUIRES_RECONCILIATION` instead of falsely trusting new chain state.
- **Discrepancy Resolution**: Administrators run `POST /api/blockchain/admin/reconcile` in the **Blockchain Monitor** tab and explicitly resolve discrepancies (`SYNC_REVOCATION_FROM_CHAIN`, `REQUEUE_FOR_REGISTRATION` when absent after reset, or `MARK_RESOLVED`). Existing PostgreSQL SHA-256 PDF hashes are never silently mutated.

---

## 5. Security Assumptions & Known Limitations

- **Dev Signer Custody Warning**: `ADMIN_SIGNER_PRIVATE_KEY` in local `.env` points to Anvil's public deterministic test Account #0 strictly for automated tests and local Docker demos. Production deployments must use hardware/MPC custody, HSM KMS, or interactive browser wallet approvals and must never reuse development mnemonics.
- **Automated vs. Interactive MetaMask Testing**: Headless Playwright E2E runs inject an EIP-1193 provider shim over `window.ethereum` signed by an Anvil test account inside Node.js so zero private keys enter frontend source code; manual Chrome/MetaMask extension testing should still be performed when demonstrating browser wallet popups live.
- **Scope Boundaries**: Legacy pre-CertiChain PDF validation (Phase 8) and bulk certificate issuance/application revocation UI (Phase 9) remain intentionally deferred to subsequent phases.
