# CertiChain – Phase 11 Guide: Smart QR Scanner, Result Enhancement & Verification Receipts

> **One Platform. Every Certificate. Trusted Verification.**

Phase 11 upgrades CertiChain's public and employer verification interfaces with browser-native QR scanning, redesigned verification outcomes and step tracing, cryptographically signed Verification Receipt PDFs, and a public receipt authenticity validator.

---

## 1. Architecture Overview

```mermaid
flowchart LR
    U["Public Verifier / Employer Browser"] -->|"ID / Live Camera (jsQR) / QR Image / PDF"| FE["PublicVerifyPage & EmployerDashboard"]
    FE -->|"GET /verifications/public/{code}?method=..."| API["FastAPI Public Verification Service"]
    FE -->|"POST /verifications/public/verify-pdf"| API
    API -->|"Read-Only RPC + Bytes32 Hash Check"| BC["CertificateRegistry.sol"]
    API -->|"ClamAV zINSTREAM Scan (PDF Uploads)"| CL["ClamAV clamd"]
    FE -->|"POST /verifications/public/receipts (+ attestation_token)"| RCP["VerificationReceipt Service"]
    RCP -->|"Canonical JSON SHA-256 + HMAC-SHA256"| PG[("PostgreSQL verification_receipts")]
    FE -->|"GET /verifications/public/receipts/{receipt_code}/pdf"| RCP
    RCP -->|"ReportLab A4 PDF + QR (/receipts/{code})"| U
    U -->|"GET /verifications/public/receipts/{receipt_code}"| VAL["ReceiptValidationPage"]
```

---

## 2. Verification Methods & QR Security Controls

### Supported Modes (`PublicVerifyPage.jsx` & `EmployerDashboard.jsx`)

1. **Enter Certificate ID (`ID_LOOKUP`):** Direct manual lookup for native (`CC-2026-...`) or institution-verified legacy (`LEG-YYYY-...`) identifiers.
2. **Scan QR Code (`QR_SCAN`):** On-demand Web `MediaDevices.getUserMedia` + `jsqr` scanner inside `QrScannerPanel.jsx`:
   - Camera activates only when the user clicks **Start Camera**.
   - Supports multi-camera selection (`enumerateDevices`), mobile front/rear toggle (`facingMode`), and hardware flashlight/torch control (`track.getCapabilities()?.torch`) when supported.
   - Prevents duplicate submissions during rapid frame loops and shuts down the camera immediately upon decoding a valid payload or navigating away.
3. **Upload Certificate PDF (`PDF_UPLOAD`):** In-memory SHA-256 computation + ClamAV malware check (`scan_and_enforce_upload`) without storing uploaded PDFs on disk.
4. **Upload QR Code Image (`QR_IMAGE`):** Pure client-side HTML5 Canvas + `jsqr` decoding (including quiet-zone padding retries for tightly cropped PNG/JPG/WebP QR codes).

### Strict QR Payload Validation (`frontend/src/utils/qrPayload.js`)

- Rejects `javascript:`, `data:`, `vbscript:`, oversized strings (`>512` chars), and angle-bracket/control characters.
- Extracts only valid CertiChain routes (`/verify/:certificateCode` or `/receipts/:receiptCode`) or safe alphanumeric codes matching `^[A-Za-z0-9][A-Za-z0-9._-]{1,119}$`.
- **Blocks arbitrary external URLs** and displays an actionable alert instead of redirecting the user off CertiChain.

---

## 3. Clear Distinction Between Lookup States & Integrity States

| Outcome Code | Banner Heading | Meaning |
| --- | --- | --- |
| `DOCUMENT_INTEGRITY_VERIFIED` | **VERIFIED** (Green) | Registered on blockchain AND uploaded PDF SHA-256 matches registered digest byte-for-byte. |
| `BLOCKCHAIN_REGISTRATION_CONFIRMED` | **VERIFIED — UPLOAD PDF TO CHECK FILE** (Emerald + Prompt) | QR / ID lookup confirmed blockchain registration; document file bytes have not yet been checked. |
| `DOCUMENT_HASH_MISMATCH` | **TAMPERED** (Red) | Uploaded PDF SHA-256 does not match the on-chain hash (`MISMATCH`). |
| `CERTIFICATE_REVOKED` | **REVOKED** (Red) | Officially revoked on-chain / governance registry; confidential notes withheld. |
| `BLOCKCHAIN_REGISTRATION_PENDING` / `LEGACY_VERIFICATION_PENDING` / `INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN` | **PENDING** (Amber) | Clearly distinguishes awaiting institutional review vs awaiting on-chain confirmation. |
| `CERTIFICATE_NOT_FOUND` | **NOT FOUND** (Grey) | No matching credential exists in CertiChain (never blindly labelled fraudulent). |
| `BLOCKCHAIN_TEMPORARILY_UNAVAILABLE` / `VERIFICATION_REQUIRES_RECONCILIATION` | **VERIFICATION UNAVAILABLE** (Amber) | Required blockchain node unavailable or state drift requires reconciliation. |

---

## 4. Downloadable Verification Receipts & Public Validator (`/receipts`)

### Security & Integrity Design

- **Database Schema (`0008_phase11_verification_receipts`):** Creates `verification_receipts` (`receipt_code`, `verifier_user_id`, `verification_status`, masked display fields, blockchain metadata, canonical `snapshot_payload`, `snapshot_hash_sha256`, `signature_hmac`, `download_count`) and links `verification_history.receipt_code`.
- **Server-Only Attestation:** Receipt creation endpoints (`POST /api/verifications/public/receipts` and `POST /api/verifications/public/receipts/pdf`) compute or validate verification state on the backend via HMAC-signed short-lived (`30m`) `receipt_attestation_token` claims or live server evaluation—client-supplied status fields are ignored.
- **Tamper-Evident Snapshots & Post-Revocation Comparison:** `GET /api/verifications/public/receipts/{receipt_code}` recomputes `snapshot_hash_sha256` and `signature_hmac` using constant-time HMAC verification (`hmac.compare_digest`), preserving historical snapshots accurately even if a certificate is revoked later, while displaying current live status side-by-side.
- **ReportLab PDF Output:** `GET /api/verifications/public/receipts/{receipt_code}/pdf` embeds a CertiChain emblem, UTC timestamp, masked PII disclosure, verification method, blockchain proof metadata, embedded QR linking back to `/receipts/{receipt_code}`, canonical SHA-256 + HMAC proof strings, QR-only warning banner when no PDF was checked, and development network notice when verifying on Chain ID `31337`.

---

## 5. Browser HTTPS Requirement & Manual Physical Camera Checklist

Modern browsers (`Chrome`, `Edge`, `Safari`, `Firefox`) restrict `navigator.mediaDevices.getUserMedia` to **Secure Contexts**:
- Supported locally on `http://localhost:5173` and `http://127.0.0.1:5173`.
- Blocked if accessed from a smartphone over plain LAN HTTP (`http://192.168.x.x:5173`); deploy behind TLS (`https://`, see `deploy/nginx/certichain.prod.conf`) or use **Upload QR Code Image** / **Enter Certificate ID**.

### Manual Real-Hardware Verification Checklist

> Note: Automated headless Chromium tests validate camera capture, QR decoding, auto-stop, and permission-denied errors using Chromium's synthetic video fixture (`--use-file-for-fake-video-capture`) and mocked `NotAllowedError`. Run this manual checklist when testing physical laptop webcams and mobile phones:

- [ ] **Laptop / Desktop Webcam (`http://localhost:5173/verify`):** Click **Scan QR Code** -> **Start Camera**, grant permission, hold a printed or second-screen certificate PDF QR code inside the green reticle; confirm automatic decode, immediate camera LED turn-off, and live verification result.
- [ ] **Multi-Camera Switching:** Connect an external USB webcam alongside an integrated webcam; verify camera selector dropdown switches feeds cleanly.
- [ ] **Permission Denial & Recovery:** Block camera permission in Chrome site settings; verify readable error alert and one-click fallback to **Upload QR Code Image** or **Enter Certificate ID Manually**.
- [ ] **Mobile Phone Rear Camera (HTTPS):** Open CertiChain over HTTPS on Android Chrome or iOS Safari; verify rear camera opens (`facingMode: environment`), **Switch Camera** toggles front/rear, and **Torch / Flashlight** appears only on supported devices.
- [ ] **Navigation Cleanup:** While camera is active on **Scan QR Code**, switch browser route or close tab; confirm OS camera indicator LED turns off immediately (`MediaStreamTrack.stop()`).
