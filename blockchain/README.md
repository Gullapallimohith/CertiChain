# CertiChain Blockchain Workspace (`blockchain/`)

Ethereum-compatible Solidity smart contract suite (`CertificateRegistry.sol`), Hardhat runtime, deployment scripts, automated tests, and verification tooling for CertiChain.

---

## 1. Architecture & Privacy Boundaries

CertiChain stores **zero student PII and zero PDF documents on-chain**:

| Field Stored On-Chain | Type | Origin / Encoding |
|---|---|---|
| `certificateId` | `bytes32` | Deterministic opaque key: `keccak256(abi.encodePacked(certificateCode))` (UTF-8 bytes of trimmed uppercase `certificate_code`, e.g., `CC-2026-HF7398-6027245A`) |
| `documentHash` | `bytes32` | Exact raw 32-byte **SHA-256** digest of finalized Phase 5 PDF bytes (`0x<64-hex>`). Never re-hashed with Keccak-256. |
| `issuer` | `address` | Checksummed wallet address of the authorized issuing institution |
| `issuedAt` | `uint64` | Block timestamp when registered on-chain |
| `state` | `CertificateState` | `UNREGISTERED (0)`, `REGISTERED (1)`, `REVOKED (2)` |
| `revokedAt` | `uint64` | Block timestamp when revoked (`0` while active) |
| `revocationReasonCode` | `uint8` | Non-sensitive numeric code (`1` Admin Error, `2` Misconduct, `3` Superseded Replacement, `4` Fraudulent Issuance, `5` Emergency Platform Intervention); detailed text stays in PostgreSQL |

---

## 2. Role Permissions & Trust Assumptions

`CertificateRegistry` inherits `@openzeppelin/contracts/access/extensions/AccessControlDefaultAdminRules.sol` (`5.1.0`):

- **`DEFAULT_ADMIN_ROLE` (Single Platform Super Admin Governance Wallet)**:
  - Protected against accidental loss via **2-step time-delayed transfer** (`beginDefaultAdminTransfer` → `ADMIN_TRANSFER_DELAY_SECONDS` → `acceptDefaultAdminTransfer`).
  - Rejects zero-address admins and excessive delays (`> 30 days`) in constructor.
  - Can authorize, suspend, and reactivate verified institution wallets, and execute `emergencyRevokeCertificate` (used for emergency platform intervention or Super Admin-approved revocation requests submitted by suspended institutions).
- **`INSTITUTION_ROLE` (Authorized Educational Institution Wallets)**:
  - Direct `grantRole`, `revokeRole`, and `renounceRole` calls for `INSTITUTION_ROLE` are **explicitly blocked** (`UseInstitutionLifecycleFunctions`) so role membership and `InstitutionRecord` state can never diverge.
  - Only `ACTIVE` institutions can call `registerCertificate` or issuer-direct `revokeCertificate`.
  - **Suspension Rule**: Suspending an institution blocks future certificate registration and direct revocation by that wallet, while **preserving validity of all previously issued certificates** unless explicitly revoked.
- **Public Verifiers / Anyone**:
  - Can call view functions (`certificateExists`, `getCertificate`, `getCertificateStatus`, `verifyCertificate`) with **zero gas** via `eth_call`.

> **Trust Disclaimer**: Platform Super Admin retains emergency revocation rights for compromised institutions or admin-reviewed revocations from suspended institutions. Furthermore, this contract has undergone automated testing and static analysis—not an independent third-party professional security audit.

---

## 3. Contract Functions & Events

### Write Functions

- `authorizeInstitution(address institution)` *(Admin only; `NONE → ACTIVE`)*
- `suspendInstitution(address institution)` *(Admin only; `ACTIVE → SUSPENDED`)*
- `reactivateInstitution(address institution)` *(Admin only; `SUSPENDED → ACTIVE`)*
- `registerCertificate(bytes32 certificateId, bytes32 documentHash)` *(Active authorized institution only; rejects zeros, duplicate IDs, and duplicate hashes)*
- `revokeCertificate(bytes32 certificateId, uint8 reasonCode)` *(Original active issuer only; suspended issuers revert with `SuspendedInstitutionCannotDirectlyRevoke`; `reasonCode != 0`)*
- `emergencyRevokeCertificate(bytes32 certificateId, uint8 reasonCode)` *(Admin only; works even when issuer is suspended)*

### Read-Only Views (`eth_call`, 0 gas)

- `isInstitutionAuthorized(address institution) → bool`
- `getInstitutionRecord(address institution) → InstitutionRecord`
- `certificateExists(bytes32 certificateId) → bool`
- `getCertificate(bytes32 certificateId) → CertificateRecord`
- `getCertificateStatus(bytes32 certificateId) → (state, issuer, issuedAt, revokedAt, revocationReasonCode, issuerCurrentlyAuthorized)`
- `verifyCertificate(bytes32 certificateId, bytes32 documentHash) → (exists, hashMatches, isRevoked, verificationStatus, issuer, issuedAt, revokedAt, revocationReasonCode, issuerCurrentlyAuthorized)`
  - Distinguishes: `"VERIFIED"`, `"TAMPERED"`, `"REVOKED"`, and `"UNREGISTERED"` (unregistered credentials are never automatically flagged as forged).

### Events

| Event | Indexed Parameters | Other Parameters |
|---|---|---|
| `InstitutionAuthorized` | `institution`, `admin` | `timestamp` |
| `InstitutionSuspended` | `institution`, `admin` | `timestamp` |
| `InstitutionReactivated` | `institution`, `admin` | `timestamp` |
| `CertificateRegistered` | `certificateId`, `documentHash`, `issuer` | `timestamp` |
| `CertificateRevoked` | `certificateId`, `revokedBy` | `reasonCode`, `timestamp` |
| `EmergencyCertificateRevoked` | `certificateId`, `admin`, `issuer` | `reasonCode`, `timestamp` |

---

## 4. Workflows (Mermaid)

### 4.1 Institution Authorization & Suspension Lifecycle

```mermaid
flowchart LR
    NONE["NONE (Unauthorized)"] -->|"authorizeInstitution(wallet)<br/>[Admin]"| ACTIVE["ACTIVE (INSTITUTION_ROLE granted)"]
    ACTIVE -->|"suspendInstitution(wallet)<br/>[Admin]"| SUSP["SUSPENDED (INSTITUTION_ROLE revoked;<br/>prior certs stay valid)"]
    SUSP -->|"reactivateInstitution(wallet)<br/>[Admin]"| ACTIVE
```

### 4.2 Certificate Blockchain Registration

```mermaid
sequenceDiagram
    actor Inst as Authorized Institution Wallet
    participant Enc as Encoding Helper (JS/Py)
    participant SC as CertificateRegistry.sol

    Inst->>Enc: certificate_code + final PDF bytes
    Enc-->>Inst: certificateId = keccak256(code), documentHash = SHA-256(pdf)
    Inst->>SC: registerCertificate(certificateId, documentHash)
    SC->>SC: Verify ACTIVE institution + non-zero + non-duplicate ID/hash
    SC-->>Inst: Emit CertificateRegistered(certificateId, documentHash, issuer, timestamp)
```

### 4.3 Public Certificate Verification (`eth_call`, 0 Gas)

```mermaid
flowchart TD
    Q["Verifier submits certificateCode + candidate PDF bytes"] --> H["Compute certificateId = keccak256(code)<br/>documentHash = SHA-256(pdf)"]
    H --> V["verifyCertificate(certificateId, documentHash)"]
    V --> E{"exists?"}
    E -- No --> U["UNREGISTERED<br/>(Not on CertiChain; not auto-marked fake)"]
    E -- Yes --> R{"isRevoked?"}
    R -- Yes --> RV["REVOKED<br/>(Show revokedAt + off-chain reason)"]
    R -- No --> M{"hashMatches?"}
    M -- No --> T["TAMPERED<br/>(Document bytes differ from SHA-256 commitment)"]
    M -- Yes --> OK["VERIFIED<br/>(Valid credential; check issuerCurrentlyAuthorized separately)"]
```

### 4.4 Certificate Revocation Workflow

```mermaid
flowchart TD
    REQ["Revocation Initiated for certificateId"] --> WHO{"Actor & Issuer Status"}
    WHO -->|"Original Issuer AND status == ACTIVE"| DIRECT["revokeCertificate(certificateId, reasonCode)"]
    WHO -->|"Issuer is SUSPENDED"| BLOCK["Direct call reverts:<br/>SuspendedInstitutionCannotDirectlyRevoke"]
    BLOCK --> ADMIN_REV["Submit Review to Super Admin (PostgreSQL)"]
    ADMIN_REV -->|"Super Admin Approves"| EMERG["emergencyRevokeCertificate(certificateId, reasonCode)"]
    WHO -->|"Super Admin Emergency"| EMERG
    DIRECT --> DONE["State = REVOKED (Irreversible)<br/>Emit CertificateRevoked"]
    EMERG --> DONE2["State = REVOKED (Irreversible)<br/>Emit EmergencyCertificateRevoked + CertificateRevoked"]
```

---

## 5. Docker Setup, Compilation, Deployment & Testing

The repository runs Hardhat inside Node.js 22 LTS (`certichain-blockchain`) via Docker Compose:

```powershell
# Start local Hardhat JSON-RPC node (bound strictly to 127.0.0.1:8545 on host)
docker compose up -d blockchain

# Compile contracts
docker exec certichain-blockchain npx hardhat compile

# Run full automated smart contract test suite with gas reporting
docker exec certichain-blockchain sh -c "REPORT_GAS=true npx hardhat test"

# Lint Solidity
docker exec certichain-blockchain npx solhint "contracts/**/*.sol"

# Deploy to running local Hardhat network
docker exec certichain-blockchain npm run deploy:local

# Run full interaction demonstration using fictional Phase 5 sample PDF
docker exec certichain-blockchain npm run demo:local
```

> **Important Local Persistence Warning**: Standard `hardhat node` runs in-memory EVM state. Restarting `certichain-blockchain` (or running `docker compose down`) **resets local blockchain state, block numbers, and deployed contract instances**—Docker volumes for `node_modules` do not persist EVM state. Whenever `certichain-blockchain` restarts cleanly, re-run `npm run deploy:local` to deploy a fresh contract instance and refresh `deployments/localhost.json`.

---

## 6. MetaMask Configuration (Local Hardhat Development)

MetaMask is **not required** for automated Hardhat tests or scripts, and should **never** be configured with production keys or mainnet ETH during local development.

1. Open MetaMask → **Networks → Add a network manually**:
   - **Network Name**: `CertiChain Hardhat Local`
   - **New RPC URL**: `http://localhost:8545`
   - **Chain ID**: `31337`
   - **Currency Symbol**: `ETH`
2. **Importing a Test Account**:
   - You may optionally import one of the ephemeral test accounts printed in `docker logs certichain-blockchain` (**strictly for local chainId 31337 testing; never reuse Hardhat's publicly known test keys on Sepolia/mainnet and never share seed phrases**).
3. Inspect local transaction confirmations by monitoring `docker logs certichain-blockchain` or querying transaction hashes exported in `deployments/localhost.json` and `deployments/demo_transactions.json`.
