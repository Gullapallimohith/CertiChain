# CertiChain — Final Project Presentation Deck (20 Slides)

1. **Slide 1 — Title Slide:** *CertiChain: Universal Blockchain-Based Certificate Verification Platform* ("One Platform. Every Certificate. Trusted Verification.") `[PLACEHOLDER: Student Names, Roll Nos, Guide, University]`
2. **Slide 2 — Problem Statement:** Credential forgery, manual registrar delays (days/weeks), PDF tampering, lack of unified public verification, and missing legacy support.
3. **Slide 3 — Motivation & Existing Gaps:** Fragmented databases lack tamper-evident provenance; naive blockchain storage exposes student PII publicly and incurs high gas costs.
4. **Slide 4 — Project Objectives:** Institutional trust gating, off-chain PII + on-chain SHA-256 architecture, QR/PDF verification, legacy preservation, bulk generation, and revocation governance.
5. **Slide 5 — Proposed Hybrid System:** Off-chain PostgreSQL 16 & private PDF storage + On-chain Ethereum `CertificateRegistry.sol` proofs.
6. **Slide 6 — System Architecture:** 4-layer diagram (`React/Vite + MetaMask` -> `Nginx` -> `FastAPI + Workers + ClamAV + Mailpit` -> `PostgreSQL + Storage + Anvil/Sepolia`).
7. **Slide 7 — Technology Stack:** React 18, Vite 6, Tailwind v4, Ethers.js v6, Recharts | Python 3.13, FastAPI, SQLAlchemy 2, Alembic, ReportLab, pyotp | Solidity 0.8.24, OpenZeppelin 5.1.0, Hardhat, Anvil, PostgreSQL 16, ClamAV, Docker.
8. **Slide 8 — User Roles & RBAC:** Super Admin, Educational Institution (+ Representatives), Student, Employer / Public Verifier (zero mandatory sign-up).
9. **Slide 9 — Institutional Trust Management:** Multi-step onboarding -> document scanning -> Super Admin review -> EIP-191 wallet verification -> `authorizeInstitution()`, clearly distinguishing platform onboarding from government accreditation.
10. **Slide 10 — Certificate Studio & SHA-256 Integrity:** 5 ReportLab templates, embedded verification URL QR code, exact byte-level SHA-256 hashing (`overwrite=False`).
11. **Slide 11 — Blockchain Integration (`CertificateRegistry.sol`):** Opaque `bytes32` Keccak-256 IDs, SHA-256 PDF hashes, 2-step `AccessControlDefaultAdminRules`, live tx confirmation & chain-reset detection.
12. **Slide 12 — QR & Uploaded PDF Verification:** Instant lookup, masked student initials (`A****`), `VERIFIED`, `TAMPERED` (1-byte sensitivity), `REVOKED`, `SUPERSEDED`, neutral `UNREGISTERED`.
13. **Slide 13 — Legacy Pre-CertiChain Verification:** Original PDF preserved untouched; institutional ledger comparison; separate immutable versioned Digital Verification Report (`v1`, `v2`).
14. **Slide 14 — Persistent Bulk Issuance:** 8-step wizard, Excel/CSV formula-injection prevention, PostgreSQL `FOR UPDATE SKIP LOCKED` worker (`500` PDFs in `22.15s`), sequential MetaMask batch tx tracking, secure ZIP export.
15. **Slide 15 — Revocation Governance & Replacement:** Privacy-preserving on-chain reason codes `1–6`, suspended institution queue -> Super Admin `emergencyRevokeCertificate()`, controlled version replacement.
16. **Slide 16 — Security Hardening (Phase 10):** TOTP 2FA + single-use recovery codes, JWT `token_version` + refresh rotation, ClamAV `zINSTREAM` quarantine (`3.6M` sigs), SMTP Mailpit queue, structured redacted logging, non-root Docker.
17. **Slide 17 — Testing & Benchmark Results:** `29/29` Hardhat tests, Slither clean, Phases 3–10 PostgreSQL + Anvil `pytest`, `pip-audit` `0` vulns, `npm audit` `0` prod vulns, `19/19` isolated PDF restore checksums verified, `500` bulk batch `22.15s`.
18. **Slide 18 — Live Demonstration Screenshots:** Landing, Admin System Health, TOTP MFA Enrollment, Bulk Batch On-Chain Confirmation, Student Certificates, Public Revocation & Mobile Verification (`e2e_phase10_*.png`).
19. **Slide 19 — Limitations & Future Enhancements:** Manual Chrome MetaMask extension popup sign-off; future L2/Merkle batching, PDF.js embedded viewer, W3C VC JSON-LD export, and Sepolia approval-gated deployment.
20. **Slide 20 — Conclusion & Q&A:** Summary of end-to-end verifiable academic trust platform & open floor for Viva questions.
