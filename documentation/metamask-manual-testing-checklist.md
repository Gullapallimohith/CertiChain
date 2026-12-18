# CertiChain — Manual MetaMask Testing Checklist

Use this checklist when demonstrating interactive MetaMask wallet popups on a developer workstation (`http://localhost:5173`) connected to the local persistent Anvil node (`http://localhost:8545`, Chain ID `31337`).

> **Security Warning**: Never import publicly known Anvil/Hardhat development private keys or mnemonics into wallets holding real assets, and never reuse them on Ethereum mainnet or public testnets.

---

## 1. Network Setup in MetaMask

1. Open MetaMask → **Settings → Networks → Add a network manually**.
2. Enter:
   - **Network Name**: `CertiChain Local Anvil`
   - **New RPC URL**: `http://localhost:8545`
   - **Chain ID**: `31337`
   - **Currency Symbol**: `ETH`
3. Verify switching to `CertiChain Local Anvil` succeeds without RPC errors.

---

## 2. Wallet Ownership Challenge & Verification (Institution Portal)

1. Import a **local-only Anvil test account** (for example Account #1–#9 printed in `docker logs certichain-blockchain`) into MetaMask solely for local testing.
2. Sign in to `http://localhost:5173/login` with an **Approved** educational institution representative account.
3. Open **Blockchain & Wallet → Connect MetaMask**.
4. Confirm MetaMask prompts you to connect the account and switch to Chain ID `31337` (test rejecting once and verifying the clean error banner, then approve).
5. Click **Sign & Verify Wallet Ownership**.
6. Inspect the MetaMask `Signature Request` popup: confirm it displays the institution name, wallet address, `Chain ID: 31337`, and single-use nonce (never a recovery phrase or private key request).
7. Click **Sign** and confirm:
   - Wallet status flips to `VERIFIED` and displays the `DEV TEST ACCOUNT` badge for known mnemonic addresses.
   - Re-submitting the same challenge fails cleanly (anti-replay guard).

---

## 3. Super Admin Blockchain Authorization

1. Sign in as Super Admin (`http://localhost:5173/login`) and navigate to **Blockchain Monitor**.
2. Inspect network health card: verify `HEALTHY`, `Chain ID 31337`, contract address matching `blockchain/deployments/latest.json`, and `Deployment continuous`.
3. Under **Institutional Wallet Authorization Governance**:
   - Either click **Authorize On-Chain** (uses configured server Governance Signer in `.env`) **OR** switch MetaMask to Anvil Account #0 (`DEFAULT_ADMIN_ROLE`) and click **MetaMask Authorize**.
4. Verify the institution row updates to `AUTHORIZED` and the transaction appears in **Global Blockchain Transaction Monitor** with `CONFIRMED`, block number, and gas used.

---

## 4. Interactive Certificate Registration & Verification

1. Sign back in as the authorized institution representative and switch MetaMask back to the institution's verified wallet.
2. Open **Certificate Studio → Create & Templates**, generate a finalized PDF + QR certificate, and click **Register On-Chain**.
3. Test edge cases in MetaMask:
   - **Wrong Account Test**: Select a different wallet in MetaMask and verify the UI blocks submission before prompting gas.
   - **User Rejection Test**: Click **Reject** in the MetaMask confirmation popup and verify the certificate stays cleanly at `PENDING_BLOCKCHAIN_REGISTRATION`.
   - **Wrong Network Test**: Switch MetaMask temporarily to Ethereum Mainnet (`Chain ID 1`) and verify automatic switch/rejection protects against mainnet submission.
4. Switch to the verified wallet on Chain ID `31337` and click **Confirm** in MetaMask.
5. Verify **Blockchain Transaction Details** opens with live RPC transaction hash, block number, gas used, and zero fake Etherscan links.
6. Copy the Certificate ID and test `http://localhost:5173/verify/<CERT_ID>` using both **Certificate ID Lookup** and **Upload PDF (SHA-256 Integrity)** (original PDF vs. 1-byte edited PDF).

---

## 5. Bulk Certificate Batch Registration, Revocation & Edge Cases

1. Open **Bulk Issuance**, generate a 2+ certificate batch, and click **Register Batch On-Chain**:
   - Confirm UI displays exact wallet confirmation count (`N MetaMask Wallet Signature(s) Required`).
   - Reject the 2nd popup intentionally and confirm the 1st certificate persists cleanly as `CONFIRMED` while the remaining item recovers cleanly on retry.
2. Open **Revocation Governance**, submit a revocation request for a registered certificate, and click **Sign & Execute Revoke Tx**:
   - Confirm MetaMask displays `revokeCertificate` call and confirm transaction.
   - Verify public verification immediately displays `Certificate Revoked`.
3. **Insufficient Funds Check**: Switch to an unfunded local wallet (`0 ETH`) after verifying or test pre-flight gas rejection and verify no broken partial state occurs.

---

## 6. Execution Status

- Automated Playwright E2E tests inject an EIP-1193 test provider signing real Anvil RPC transactions.
- **Physical Chrome MetaMask Extension Sign-Off:** `PENDING USER EXECUTION` (to be executed interactively in Chrome with MetaMask installed before live demonstration).
