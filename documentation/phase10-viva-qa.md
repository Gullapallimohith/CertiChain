# CertiChain — Project Viva Questions & Architecture-Backed Answers (55 Q&As)

### Core Architecture & Blockchain Fundamentals

1. **Why is blockchain necessary for CertiChain instead of using only PostgreSQL?**  
   PostgreSQL is a mutable database controlled by platform administrators. Anchoring the finalized PDF's SHA-256 digest, opaque certificate identifier, issuer address, and revocation state on Ethereum (`CertificateRegistry.sol`) creates an independently verifiable, append-only public proof so any employer can detect retroactive record tampering or database compromise without contacting the university.
2. **Why not use only the blockchain without PostgreSQL?**  
   Storing student names, PDFs, search indexes, batch queues, notifications, and workflow states directly on Ethereum would violate student privacy (public permanent exposure of PII), incur prohibitive gas fees, and prevent rich relational queries or role-based access control.
3. **Does blockchain guarantee that an institution's academic information is factually true?**  
   No. Blockchain guarantees **immutability and issuer provenance** from the moment of registration (proof that wallet `X` anchored hash `H` at timestamp `T`). Truthfulness at issuance depends on institutional governance and onboarding verification (**Institutional Trust Management**).
4. **Does CertiChain approval mean an institution is government-accredited?**  
   No. CertiChain explicitly distinguishes platform onboarding/authorization from statutory government or UGC/AICTE accreditation on onboarding disclaimers, dashboards, and `/terms`.
5. **What is written on-chain in `CertificateRegistry.sol`, and what stays off-chain?**  
   On-chain stores only `bytes32 certificateId` (Keccak-256 of certificate code), `bytes32 documentHash` (raw PDF SHA-256), `address issuer`, `uint64 issuedAt`, `CertificateState state`, `uint64 revokedAt`, and `uint8 reasonCode`. Student names, emails, registration numbers, PDFs, and private revocation explanations remain strictly off-chain in PostgreSQL and private storage.
6. **Why are student details not stored on-chain?**  
   Public blockchains are immutable and readable by anyone worldwide. Storing PII on-chain makes erasure/correction impossible and leaks private student records.
7. **Is CertiChain completely decentralized?**  
   No. CertiChain is a practical **hybrid architecture**: institutional onboarding, user identity, student privacy masking, batch queues, and PDF storage are managed centrally by the platform API/PostgreSQL, while credential integrity digests, issuer authorizations, and revocation states are anchored on Ethereum.
8. **Why use Keccak-256 for the certificate ID and SHA-256 for the document hash?**  
   Solidity natively works with `bytes32` Keccak-256 deterministic identifiers, whereas SHA-256 is the universal cryptographic file checksum computable on standard systems (`hashlib`, OpenSSL, browser/employer tools) directly against the exact finalized PDF bytes.
9. **What happens if even a single byte in a certificate PDF changes?**  
   The SHA-256 hash changes completely due to the avalanche effect, causing `verifyCertificate()` and public PDF upload verification to immediately report `DOCUMENT_TAMPERED_OR_MISMATCH`.
10. **What happens if someone copies a valid QR code onto a fake certificate?**  
    Scanning the QR code shows the authentic metadata and *masked* student name registered for that ID. When the verifier uploads the fake PDF into the **PDF Integrity Check**, its SHA-256 digest does not match the on-chain hash (`TAMPERED`).
11. **What happens if the blockchain RPC node is temporarily unavailable?**  
    FastAPI remains operational using degraded readiness indicators (`/health/ready`), prevents false "Blockchain Verified" claims, blocks new on-chain submissions until RPC recovers, and resumes background monitoring automatically when the node returns.
12. **How do Anvil (`31337`) and Hardhat differ in CertiChain?**  
    Hardhat compiles `CertificateRegistry.sol`, runs our 29 Mocha/Chai unit tests + Solhint, and executes deployment scripts (`scripts/deploy.js`). Anvil runs the local persistent JSON-RPC node (`--state /data/anvil-state.json`) inside Docker so on-chain state survives container restarts.
13. **How does CertiChain detect if a local blockchain was wiped or reset?**  
    The backend compares the live `eth_chainId`, contract bytecode at the deployed address, and `deployment_block_hash` stored in `blockchain_deployments` (`latest.json`). Mismatches trigger `chain_reset_detected=True` and create reconciliation records rather than falsely confirming stale transactions.
14. **How does MetaMask wallet ownership verification prevent wallet spoofing?**  
    Institutions cannot simply paste any address. They must sign an expiring, single-use EIP-191 nonce challenge (`wallet_ownership_challenges`) recovered with `Account.recover_message` before the address is linked.
15. **Are institution private keys ever stored on the server or frontend?**  
    No. Institution transactions (`registerCertificate`, issuer `revokeCertificate`) are signed client-side inside MetaMask/EIP-1193. Only the Super Admin governance signer (for `authorizeInstitution` / `emergencyRevokeCertificate`) runs via server environment configuration—and production validation rejects known Hardhat/Anvil keys.

### Institutional Governance, Revocation & Replacement

16. **What happens to previously issued certificates when an institution is suspended?**  
    Previously anchored certificates **remain valid**; suspension disables *new* issuance (`require_approved_institution` + contract `suspendInstitution`) without retroactively invalidating alumni credentials.
17. **How can a suspended institution revoke an erroneous certificate?**  
    Direct issuer calls to `revokeCertificate()` revert when suspended. Instead, the suspended institution submits a revocation governance request (`PENDING_ADMIN_APPROVAL`), which a Super Admin reviews and executes on-chain via `emergencyRevokeCertificate()`.
18. **What happens when an institution issues a certificate with incorrect details?**  
    Finalized PDFs are never overwritten. The institution performs a **Controlled Replacement** (`POST /api/certificates/{id}/replace`), marking v1 `is_superseded=true`, generating immutable v2, and revoking v1 on-chain when anchored.
19. **How does CertiChain classify an unregistered certificate ID?**  
    As `CERTIFICATE_UNREGISTERED` with a neutral explanation that the ID is not registered on CertiChain—never automatically accusing the holder of forgery.
20. **How are confidential revocation explanations protected?**  
    Private justifications stay in `certificate_revocations.reason` in PostgreSQL; only numeric codes `1–6` (`RevocationReasonCode`) go on-chain and map to generic category labels publicly.

### Legacy Certificates & Bulk Issuance

21. **How are legacy pre-CertiChain certificates verified without tampering with the file?**  
    Students upload the original unmodified PDF; CertiChain hashes its raw bytes with SHA-256, never overlays a QR code onto it, and generates a separate versioned **Digital Verification Report PDF** (`verification_report_v1.pdf`, `v2.pdf`, ...) preserving earlier versions immutably.
22. **Why not use OCR alone to approve legacy certificates?**  
    Scanned certificates can be photoshopped easily; mandatory institutional review against student ledgers prevents automated spoofing.
23. **How are large bulk batches (up to 500 students) processed without crashing or losing state on restart?**  
    Items persist in `certificate_issuance_batches` and `certificate_issuance_batch_items` using PostgreSQL row locking (`FOR UPDATE SKIP LOCKED`), with startup crash recovery (`recover_interrupted_batches`) and mid-batch institutional suspension checks per item.
24. **Why does bulk blockchain registration execute individual transactions instead of wiping and upgrading the contract?**  
    Preserving the audited `CertificateRegistry.sol` protects all historical on-chain certificates; partial batch failures stay isolated per item while confirmed certificates remain anchored.
25. **How are ZIP batch downloads secured?**  
    Cross-institution requests fail `403`, paths validate with `ensure_within_base`, unrelated documents are excluded, and archive size enforces `MAX_ZIP_DOWNLOAD_MB`.

### Security, Auth, MFA, Malware, Email & Infrastructure

26. **How are passwords stored and validated?**  
    Hashed with salted `bcrypt` (`rounds=12`). Registration/reset enforces 8+ characters with uppercase, lowercase, and digit plus non-trivial check.
27. **How does CertiChain prevent brute-force login and account enumeration?**  
    5 consecutive wrong passwords lock the account for `LOGIN_LOCKOUT_MINUTES=10` (`429`); login errors and `/auth/forgot-password` return uniform non-enumerating responses.
28. **How does TOTP Two-Factor Authentication work?**  
    `pyotp` generates a base32 secret stored Fernet-encrypted (`totp_pending_secret_encrypted`), confirmed via current password + valid 6-digit OTP (`totp_enabled=True`), issuing 8 single-use HMAC-SHA256 hashed recovery codes displayed once.
29. **How do logout and `logout-all` invalidate JWTs immediately?**  
    `/logout` persists the token's `jti` into `revoked_tokens`; `/logout-all` (and password resets) increment `user.token_version` (`tv` claim) and revoke all refresh tokens in `refresh_tokens`.
30. **How does refresh token reuse detection work?**  
    Every refresh token belongs to a `family_id` and rotates on use. Replaying an already-rotated token revokes the entire token family immediately (`401`).
31. **How are deactivated additional representatives blocked immediately?**  
    Both `authenticate_user` and `get_current_user` verify `InstitutionRepresentative.is_active` and `invitation_status=ACTIVE`, returning `403` even if an older JWT was cached.
32. **How does ClamAV malware integration handle infected files and downtime?**  
    Uploads stream over TCP (`zINSTREAM`) to `clamav:3310` (`3.6M+` signatures). Infected files (tested with harmless EICAR) move to `storage/quarantine/`, log to `file_scan_records`, and fail `422`. Production config enforces `MALWARE_FAIL_CLOSED=true` (`503` if scanner unreachable).
33. **How is spreadsheet formula injection prevented?**  
    Imports reject cells beginning with `=`, `+`, `-`, `@`, `\t`, `\r`; CSV/XLSX report exports prefix dangerous cells safely.
34. **How are emails sent reliably without blocking HTTP responses or losing failed messages?**  
    `email_service.py` queues HTML/text records in `email_delivery_logs`, attempts immediate dispatch to SMTP (Mailpit in dev), and retries failures with exponential backoff inside `_email_worker_loop`.
35. **How does public verification protect student PII?**  
    Names are masked (`A**** F********`), registration numbers/emails are omitted, and confidential revocation text/supporting evidence stays off-limits to unauthenticated callers.
36. **What happens during a database crash recovery drill?**  
    `scripts/backup/verify_restore_isolated.ps1` restores `pg_dump -Fc` into an isolated DB `certichain_restore_verify` (never touching `certichain_db`) and verifies all restored PDFs still match PostgreSQL `document_hash_sha256`.
37. **How does production Docker differ from development Docker?**  
    `docker-compose.prod.yml` runs multi-stage non-root containers, unprivileged Nginx CSP proxy, private internal networks (PostgreSQL & ClamAV unexposed on host), no local Anvil/dev wallets, and fail-closed startup secret checks.
38. **Why add composite PostgreSQL indexes in Phase 10?**  
    To eliminate full sequential sorts on institution analytics (`(institution_id, status, issue_date)`), audit filtering (`(entity_type, created_at)`), and unread notifications (`(user_id, is_read, created_at)`).
39. **How is concurrency handled during approval or batch execution?**  
    Row-level PostgreSQL locks (`SELECT ... FOR UPDATE` and `FOR UPDATE SKIP LOCKED`) prevent double legacy approvals, duplicate revocations, and double batch picking across workers.
40. **Why were custom error codes and two-step admin transfer used in `CertificateRegistry.sol`?**  
    Custom Solidity errors reduce gas cost compared to string reverts, and OpenZeppelin `AccessControlDefaultAdminRules` requires a 2-step time-delayed transfer to prevent accidental admin key loss.
41. **What security headers does FastAPI / Nginx return?**  
    `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `X-Request-ID`, plus strict CSP in production Nginx.
42. **Why did Vite split chunks (`react-vendor`, `web3-vendor`, `charts-vendor`)?**  
    To keep production bundle chunks under `480 kB` for faster parallel browser caching while isolating Ethers.js and Recharts.
43. **How does Playwright test wallet interactions vs manual MetaMask?**  
    Playwright injects an EIP-1193 dev-wallet provider signing real Anvil RPC transactions; manual MetaMask popup, account switch, and wrong-network UX flows are documented separately in `metamask-manual-testing-checklist.md`.
44. **How is Git history kept clean of secrets?**  
    `.env`, private `storage/`, `backups/`, and `.pdf` artifacts are gitignored, Super Admins provision via CLI, and Gitleaks CI + `git grep` audits verify zero secrets in commits.
45. **How would you scale CertiChain horizontally in production?**  
    Run stateless FastAPI replicas behind a load balancer backed by managed PostgreSQL + S3/encrypted object storage + dedicated Redis/Celery or `FOR UPDATE SKIP LOCKED` workers + Ethereum RPC provider (Sepolia/Mainnet/L2 Rollup).
46. **What is the gas implication of L1 Ethereum vs L2 / Sepolia?**  
    Each certificate costs one transaction (`~140k–180k` gas locally); deploying on an EVM L2 (Optimism/Arbitrum/Polygon) or EIP-4337/Merkle batching reduces L1 costs dramatically as a Phase 11+ enhancement.
47. **How are PDFs generated cleanly without headless browser fragility?**  
    Server-side via Python `ReportLab` supporting 5 customizable A4 templates, embedded QR verification URL PNGs, and safe long-text wrapping.
48. **How does Student account linking avoid account-takeover via unverified emails?**  
    Students are never auto-linked on email match alone; an institution issues an explicit single-use hashed linking token that the authenticated student confirms together with their registration number.
49. **Why does the Employer dashboard offer an unauthenticated preview and an authenticated history tab?**  
    Verification requires zero friction or login (public right), while signing in as an Employer lets HR teams maintain private verification history and analytics.
50. **How does Phase 14 integrate Google & Microsoft OAuth 2.0 / OIDC without weakening existing security?**  
    CertiChain implements backend-managed Authorization Code Flow with `S256` PKCE, CSRF binding cookies, single-use `state`/`nonce` database records, RS256 JWKS ID-token signature/issuer/audience checks, tenant-aware Microsoft `tid` validation, optional passwordless local accounts (`user_oauth_identities`), explicit authenticated linking (never auto-merging accounts on email match), enforced TOTP MFA challenges, and preservation of single-use expiring student academic linking tokens.
51. **How does Phase 15 implement passwordless Email OTP login and registration safely without OAuth credentials?**  
    CertiChain generates cryptographic 6-digit single-use codes with 5-minute validity, 60-second resend cooldown, max 5 attempts, keyed HMAC-SHA256 storage (`email_otp_challenges`), redacted SMTP delivery logs, strict anti-enumeration responses, role-restricted onboarding (`STUDENT`/`EMPLOYER`/`INSTITUTION` without auto-linking students or approving institutions), and mandatory TOTP MFA checks for MFA-enabled existing accounts.
52. **What are the known limitations of CertiChain today?**  
    Live external Google & Microsoft OAuth sign-in awaits the project owner's real provider client IDs and secrets; production internet email delivery requires live SMTP configuration (local dev uses Mailpit); manual Chrome MetaMask popup verification awaits user browser execution; live Sepolia testnet deployment awaits RPC/signer configuration; formal third-party legal/pentest certification is out of academic scope.
51. **How does `audit_logs` avoid leaking sensitive payloads?**  
    Metadata is explicitly sanitized (no passwords, JWTs, recovery codes, or raw private keys), and structured application logs run through `SensitiveDataRedactingFilter`.
52. **What ensures a finalized certificate PDF is never silently altered?**  
    `write_private_bytes(..., overwrite=False)` raises `409 Conflict` if an existing path exists, and replacement issues a new version `v2` rather than mutating `v1`.
53. **How is blockchain event integrity checked instead of trusting only `tx_hash`?**  
    `blockchain_tx_service` waits for configured confirmations, parses the receipt log for `CertificateRegistered` / `CertificateRevoked`, and calls `getCertificate()` on-chain to verify hash, ID, and issuer match before updating PostgreSQL.
54. **What does `/health/live` vs `/health/ready` vs `/api/admin/system-health` report?**  
    `/health/live` confirms process responsiveness; `/health/ready` checks PostgreSQL + blockchain + fail-closed ClamAV readiness; `/api/admin/system-health` (Super Admin only) exposes pool stats, disk free space, scan/quarantine counts, email queue logs, and batch counts.
55. **How are CSV/Excel exports protected if opened in Microsoft Excel?**  
    Every exported cell beginning with `=`, `+`, `-`, `@`, `\t`, or `\r` is neutralized with a leading apostrophe (`'`), preventing client-side spreadsheet formula execution.
