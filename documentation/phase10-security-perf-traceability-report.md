# CertiChain — Phase 10 Security, Performance, Recovery & Requirements Traceability Report

> **Scope Disclaimer:** Security assessments and testing documented here reflect controlled automated and manual verification against local Docker environments (`PostgreSQL 16`, `Anvil 31337`, `ClamAV`, `Mailpit`, `Playwright`). They do not claim formal third-party penetration-test certification or independent legal/regulatory compliance certification.

---

## 1. OWASP Top 10 Application Security Assessment & Remediation

| ID | Category | Finding / Control Reviewed | Severity | Remediation / Control Verified |
|---|---|---|---|---|
| SEC-01 | A01 Broken Access Control | Public API interceptor blocked unauthenticated `/auth/forgot-password`, `/auth/reset-password`, `/auth/accept-representative-invite` | **Medium** | Added all public auth routes to `PUBLIC_ROUTE_PREFIXES` in `frontend/src/services/api.js`; verified via Playwright E2E |
| SEC-02 | A01 Broken Access Control | `upload_student_photo` referenced `current_user.id` without dependency injection; `legacy.py` admin monitor lacked `LegacyVerificationAuditLog` import | **High** | Fixed dependency injection in `backend/app/api/routes/students.py` & import in `backend/app/api/routes/legacy.py` after `ruff` check |
| SEC-03 | A01 Broken Access Control | Deactivated additional institution representatives could retain session access until JWT expiry | **High** | Enforced live active-representative verification at both `authenticate_user()` login and `get_current_user()` dependency (`403 Forbidden`), verified in pytest |
| SEC-04 | A07 Auth Failures | Session invalidation needed on password change, MFA disable, and session hijack recovery | **Medium** | Added JWT `token_version` (`tv` claim), single-use `RefreshToken` rotation with reuse family revocation, 5-attempt lockout, and `POST /api/auth/logout-all` |
| SEC-05 | A07 Auth Failures | Privileged Super Admin / Institution accounts lacked 2FA | **Medium** | Implemented optional TOTP MFA (`pyotp`), QR enrollment, password-reauthenticated confirmation, Fernet-encrypted secrets, and 8 single-use HMAC-hashed recovery codes |
| SEC-06 | A04 Insecure Design / Upload | Malware scanning hook was `NOT_CONFIGURED` | **High** | Integrated ClamAV `zINSTREAM` TCP scanner (`clamav:3310`, `3.6M+` signatures), quarantine isolation (`storage/quarantine/`), `FileScanRecord` audit persistence, EICAR rejection (`422`), and production fail-closed (`503`) |
| SEC-07 | A06 Vulnerable Components | Frontend transitive dependency `ws >=8.0.0 <8.23.0` (DoS GHSA-37g9-w4hg-h9qr via `ethers`) | **Medium** | Pinned `"overrides": { "ws": "^8.23.0" }` in `frontend/package.json`; `npm audit --omit=dev` now reports `0 vulnerabilities` |
| SEC-08 | A05 Misconfiguration | Production config needed strict startup rejection of weak secrets/dev keys and security headers | **Medium** | Added `Settings.validate_production_configuration()`, middleware (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `X-Request-ID`), and non-root `Dockerfile.prod` + internal-network `docker-compose.prod.yml` |
| SEC-09 | A09 Logging Failures | Risk of sensitive tokens/passwords leaking to application logs | **Low** | Implemented JSON structured logger with `SensitiveDataRedactingFilter` masking bearer JWTs, passwords, and hex private keys |
| SEC-10 | A03 / Injection & Traversal | CSV/XLSX formula injection and private PDF path traversal | **Low (Mitigated)** | Pre-validated spreadsheet cells (`=`, `+`, `-`, `@`, `\t`, `\r` blocked), neutralized exports, and `ensure_within_base` canonical path enforcement |
| SEC-11 | Smart Contract Analysis | Slither static analysis (`solc 0.8.24`, 81 detectors) + Solhint `5.0.3` on `CertificateRegistry.sol` | **Informational** | Zero High/Critical issues. Observed 26 low/info notices: benign enum equality checks, `block.timestamp` metadata comparisons, and OpenZeppelin `Math.mulDiv` internals |

---

## 2. Dependency, Static Analysis & Secret Scan Summary

- **Python Backend (`pip-audit -r requirements.txt`)**: `No known vulnerabilities found`.
- **Frontend Production Dependencies (`npm audit --omit=dev`)**: `found 0 vulnerabilities` (after `ws` override).
- **Blockchain Dev/Contract Dependencies (`npm audit` in `blockchain/`)**: `53` transitive dev-tooling advisories (`17` high in Hardhat dev tree `@ethersproject/*` / `hardhat-toolbox`); not bundled into production backend or frontend runtime containers.
- **Smart Contract Lint & Static Analysis**: `solhint "contracts/**/*.sol"` returned `0` errors; `slither contracts/CertificateRegistry.sol` reported `0` high/critical flaws across 12 contracts / 81 detectors.
- **Secret Scan (`git grep` & working tree audit)**: Zero private keys, `.env` files, or raw credentials committed in repository or Git history.

---

## 3. PostgreSQL Optimization & Backup / Disaster Recovery

### 3.1 Migration `0007_phase10_hardening` Optimization Indexes & Pool Config
- Added composite indexes: `ix_audit_logs_entity_created_at`, `ix_audit_logs_created_at`, `ix_certificates_inst_status_issue_date`, `ix_certificates_inst_created_at`, `ix_students_inst_dept_grad_year`, `ix_blockchain_tx_inst_status_created`, and `ix_notifications_user_read_created`.
- Configured SQLAlchemy pooling: `pool_pre_ping=True`, `pool_size=10`, `max_overflow=20`, `pool_timeout=30`, `pool_recycle=1800`.

### 3.2 Backup & Isolated Restoration Verification
- Executed `scripts/backup/backup_all.ps1` + `scripts/backup/verify_restore_isolated.ps1` into isolated `certichain_restore_verify` (never touching active `certichain_db`):
  - **Restored Row Counts**: `users=52`, `institutions=21`, `certificates=19`, `blockchain_transactions=28`.
  - **PDF SHA-256 Integrity Check**: **`19/19` restored certificate PDFs matched PostgreSQL SHA-256 digests**.
  - **Anvil Snapshot**: `ANVIL_STATE_PRESENT=True` alongside `deployments/latest.json`.

---

## 4. Controlled Performance & Bulk Scalability Benchmark

Executed cleanly in an isolated benchmark container (`certichain-bench-api`, 2 Uvicorn workers) against PostgreSQL 16 (`certichain_bench_db`, dropped after test) and live Anvil:

| Workload Scenario | Requests | Concurrency | Avg (ms) | p50 (ms) | p95 (ms) | p99 (ms) | RPS | Error Rate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Liveness (`/health/live`) | 60 | 15 | 72.84 | 35.20 | 289.26 | 290.65 | 197.56 | 0.0% |
| Public ID + Live Chain Verify | 40 | 10 | 424.97 | 529.20 | 690.15 | 779.54 | 22.45 | 5.0% (2/40)* |
| Blockchain Health Read | 40 | 10 | 105.73 | 115.03 | 158.16 | 161.37 | 86.48 | 0.0% |
| Student Search (500 rows) | 40 | 10 | 193.99 | 181.34 | 344.67 | 376.19 | 47.75 | 0.0% |
| Institution Overview | 40 | 10 | 42.98 | 40.68 | 59.32 | 63.31 | 213.82 | 0.0% |
| Institution Analytics | 30 | 10 | 77.83 | 81.48 | 97.65 | 98.84 | 118.17 | 0.0% |
| CSV Report Export | 20 | 5 | 28.34 | 30.63 | 40.66 | 46.05 | 162.92 | 0.0% |
| Authenticated Login (`bcrypt`) | 20 | 5 | 230.69 | 232.74 | 244.54 | 245.59 | 21.45 | 0.0% |
| Single PDF + QR + SHA-256 Gen | 15 | 5 | 79.08 | 77.41 | 122.29 | 123.64 | 59.37 | 0.0% |

*\*Note: 2 of 40 concurrent verification requests hit `429` rate-limiter threshold (`30/minute` configured decorator) on the public lookup endpoint during concurrent burst testing.*

### Progressive Bulk Certificate Generation Scaling (`PostgreSQL + ReportLab + QR + SHA-256`)

| Batch Size | Status | Succeeded | Failed | Total Elapsed (s) | Throughput (certs/sec) |
|---:|---|---:|---:|---:|---:|
| 10 | COMPLETED | 10 | 0 | 0.38 | 26.32 |
| 50 | COMPLETED | 50 | 0 | 1.78 | 28.09 |
| 100 | COMPLETED | 100 | 0 | 4.08 | 24.51 |
| 500 | COMPLETED | 500 | 0 | 22.15 | 22.57 |

Container resource snapshot under load (`run_phase10_load_test.py` first run): `certichain-bench-api` `0.83%–1.10%` CPU / `351.3 MiB` RAM; `certichain-postgres` `0.31%–1.18%` CPU / `171.7 MiB` RAM; `certichain-blockchain` `0.21%` CPU / `42.89 MiB` RAM.

---

## 5. Starlette / httpx Deprecation Warning Investigation

Pytest reports:
`StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`
Inspection confirms `fastapi==0.168.3` / `starlette==1.10.0` (with `httpx==0.29.0`) emits this informational deprecation notice for future `TestClient` compatibility. `httpx>=0.28.0` is intentionally retained to maintain full compatibility with `fastapi` / `pytest` without introducing unstable pre-release pins.

---

## 6. Sepolia Testnet Deployment Checklist & Safe Test ETH Notes

1. Populate `environments/.env.sepolia` from [environments/.env.sepolia.example](file:///c:/All%20Files/Personal/CertiChain/environments/.env.sepolia.example) (keep strictly separate from local `.env` and `certichain_db`).
2. Fund a **dedicated testnet-only deployer wallet** using an official public Sepolia faucet (e.g., Chainlink Faucet, Google Cloud Web3 Faucet, or Alchemy Sepolia Faucet) — never use mainnet funds or well-known Hardhat mnemonic keys.
3. Run deployment **only after explicit project owner approval**: `npx hardhat run scripts/deploy.js --network sepolia`.
4. Point backend `BLOCKCHAIN_DEPLOYMENT_FILE=/app/blockchain-meta/sepolia.json`, `CHAIN_ID=11155111`, `REQUIRED_CONFIRMATIONS=2`, and `BLOCK_EXPLORER_BASE_URL=https://sepolia.etherscan.io`.

---

## 7. Complete Requirements Traceability Matrix (Phases 1–10)

| Phase | Scope | Verification Mechanism | Status |
|---|---|---|---|
| Phase 1 | Architecture, Schema, API, Smart Contract Spec | Approved design baseline (`certichain_architecture.md`) | Completed |
| Phase 2 | Responsive React + Vite + Tailwind UI | `vite build` (`4.78s–5.61s`), Playwright responsive checks | Completed |
| Phase 3 | PostgreSQL 16, Alembic, JWT Auth, RBAC, Audit Logs | Pytest (`test_auth.py`, `test_rbac_and_isolation.py`, `test_database_and_validation.py`) | Passed |
| Phase 4 | Institution Onboarding, Trust Workflow, Docs, Representatives, Notifications | Pytest (`test_institution_trust.py`, `test_phase4_trust_and_docs.py`) + E2E | Passed |
| Phase 5 | Student CRUD, Excel/CSV Import, 5 PDF Templates, SHA-256, QR, Replacement | Pytest (`test_phase5_students_and_certs.py`) + Performance Benchmark | Passed |
| Phase 6 | Solidity `CertificateRegistry`, Hardhat, Solhint, 29 Contract Tests | `npx hardhat test` (`29 passing`), `solhint` (`0 errors`), `slither` | Passed |
| Phase 7 | Live Web3.py Integration, EIP-191 Wallet Challenges, Persistent Anvil, Public PDF Verify | Pytest (`test_phase7_blockchain_integration.py`) + Restart Persistence | Passed |
| Phase 8 | Legacy Unmodified PDF Upload, SHA-256 Preservation, Versioned Reports, Blockchain Anchor | Pytest (`test_phase8_legacy_verification.py` + `test_phase10...`) | Passed |
| Phase 9 | Bulk Wizard, Persistent Worker, Sequential MetaMask Batch, Revocations, Governance, Analytics | Pytest (`test_phase9_bulk_revocation_analytics.py`) + `pw_phase9_e2e.mjs` | Passed |
| Phase 10 | Auth Hardening, TOTP MFA, ClamAV (`3.6M` sigs), Mailpit SMTP, Prod Docker, CI/CD, Backups, Load Tests, Docs | Pytest (`test_phase10_security_mfa_malware_email.py`), `pip-audit`, `npm audit`, Backup/Restore (`19/19`), Load (`500` batch `22.15s`), Playwright E2E | Passed |
| Phase 12–13 | Offline 10-Language i18n, Urdu RTL, WeasyPrint Bilingual Receipts, Light/Dark/System Themes, Adaptive Typography | Pytest (`test_phase12_i18n_and_receipts.py`, `test_phase13_theme_preferences.py`), Locale parity (`0` missing keys), Playwright E2E across 10 languages & themes | Passed |
| Phase 14 | Google & Microsoft OAuth 2.0 / OIDC + PKCE (`S256`), Onboarding, Existing Account Linking, Connected Accounts, `0011` Migration | Pytest (`test_phase14_oauth_authentication.py`, mocked RS256 OIDC), Playwright E2E (mocked OIDC HTTP server) | Passed (Mocked OIDC; Live Google/Microsoft Sign-In Requires Owner Credentials) |
| Phase 15 | Passwordless Email OTP (`0012_phase15_email_otp`), **Continue with Email**, Hidden Unconfigured Social Buttons, Keyed HMAC OTP, Live Mailpit & Production Fail-Closed | Pytest (`66/66` incl. 10 Phase 15 Email OTP suites), Ruff (`0` errors), `pip-audit` (`0` unignored), `npm ci` + Vite build + `npm audit` (`0` vulns), Hardhat (`29/29`), Solhint (`0`), Slither (`0` High/Critical), Gitleaks (`0` leaks), Trivy (`0` High/Critical on `backend:ci`/`frontend:ci`), Playwright E2E with live Mailpit SMTP | Passed |
| Manual | Physical Chrome MetaMask extension popup sign-off, Live Google/Microsoft OAuth Credentials & Sepolia deploy | [metamask-manual-testing-checklist.md](file:///c:/All%20Files/PROJECTS/CertiChain/documentation/metamask-manual-testing-checklist.md), [phase14-social-authentication-guide.md](file:///c:/All%20Files/PROJECTS/CertiChain/documentation/phase14-social-authentication-guide.md), [phase15-email-otp-authentication-guide.md](file:///c:/All%20Files/PROJECTS/CertiChain/documentation/phase15-email-otp-authentication-guide.md) & CI workflow (`.github/workflows/ci-devsecops.yml`) | Pending Owner Credentials / Execution |

---

## 8. Production Deployment Readiness Checklist

- [ ] Set `APP_ENV=production`, `DEBUG=false`, strong 64-char `SECRET_KEY`, explicit Fernet `MFA_ENCRYPTION_KEY`, strong `POSTGRES_PASSWORD` (tested via `validate_production_configuration()`).
- [ ] Configure real HTTPS domain + TLS certificates in [deploy/nginx/certichain.prod.conf](file:///c:/All%20Files/Personal/CertiChain/deploy/nginx/certichain.prod.conf) (`8443`/`443`) and restrict `CORS_ORIGINS`.
- [ ] Configure production SMTP provider credentials (`SMTP_HOST`, `SMTP_PORT=587`, `SMTP_USE_TLS=true`) and monitor `email_delivery_logs`.
- [ ] Ensure `MALWARE_FAIL_CLOSED=true` with ClamAV signature updates (`freshclam`) enabled on the private Docker network.
- [ ] Provision production hardware-backed/KMS-protected admin signer and never deploy Hardhat/Anvil keys.
- [ ] Enable scheduled off-site backups (`scripts/backup/backup_all.sh`) and periodic isolated restoration drills (`scripts/backup/verify_restore_isolated.sh`).
