# Phase 15 – Passwordless Email OTP Authentication Guide

> **Status:** Implemented, migrated (`0012_phase15_email_otp`), tested across backend/Mailpit/Playwright suites, and integrated alongside Phase 14 Google & Microsoft OAuth.

---

## 1. Overview & Authentication Behavior

CertiChain allows any user (`Gmail`, `Outlook`, `Hotmail`, `Yahoo`, institutional domains, and any valid email address) to register or sign in without creating a password or requiring Google/Microsoft OAuth credentials:

1. **Continue with Email:** Available directly on `/login` and `/register`. Unconfigured Google/Microsoft buttons are automatically hidden on public login/registration forms until their server credentials are set, leaving **Continue with Email** and traditional email + password cleanly separated by the **OR** divider.
2. **6-Digit Single-Use OTP Request:** Entering an email address issues a single-use 6-digit numeric code valid for **5 minutes**, enforces a **60-second resend cooldown**, and delivers the localized email synchronously via Mailpit (`SMTP_HOST=mailpit:1025` in local development) or configured SMTP in production.
3. **Interactive Verification UI:** Supports 6-digit individual inputs with automatic forward focus, Backspace navigation, Arrow key movement, clipboard 6-digit paste, **Change email**, resend countdown, Light/Dark/System themes, all 10 languages, and Urdu RTL (`dir="rtl"` with isolated LTR digit boxes).
4. **Role Selection for New Users:** First-time email addresses do **not** create a `users` row during OTP verification; instead they receive a one-time onboarding ticket (`POST /api/auth/email-otp/onboarding/complete` or `/institution`) to select **Student**, **Employer / Verifier**, or **Institution** and accept CertiChain's Terms & Privacy Policy. `SUPER_ADMIN` registration is strictly blocked.
5. **Existing Users & MFA Preservation:** Existing accounts sign directly into their role dashboard without duplicate account creation, preserving student links, institutions, certificates, and connected social identities. Accounts with **TOTP MFA** enabled cannot complete login with email OTP alone and are prompted for their authenticator code (`POST /api/auth/email-otp/mfa-verify`).
6. **Governance & Academic Linking Preserved:** Passwordless `INSTITUTION` accounts enter `PENDING` review with document uploads before approval; `STUDENT` accounts never auto-link on email match alone and must confirm institutional registration number + single-use expiring verification token in **Link Academic Record**.

---

## 2. Database & Backend API Endpoints

### Migration (`0012_phase15_email_otp`)
- Creates `email_otp_challenges` (`id`, `email`, `otp_hash`, `salt`, `attempts`, `max_attempts`, `expires_at`, `resend_available_at`, `consumed_at`, `invalidated_at`, `client_language`, `client_theme`, `requested_ip`, `user_agent`, `created_at`) with indexes on `email`, `expires_at`, `created_at`, and `(email, created_at)`.

### API Endpoints (`/api/auth/email-otp/...`)

| Method | Path | Auth Required | Purpose |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/auth/email-otp/request` | Public (`12/minute`) | Generates single-use 6-digit OTP, stores keyed HMAC hash, redacts log body, dispatches localized SMTP/Mailpit email, returns uniform anti-enumeration response (`expires_in_seconds: 300`, `cooldown_seconds: 60`). |
| `POST` | `/api/auth/email-otp/verify` | Public (`20/minute`) | Validates 6-digit OTP in constant time (`max_attempts=5`), enforces single-use + 5-min expiry, returns direct JWT (`login`), `mfa` ticket, or `onboarding` ticket. |
| `POST` | `/api/auth/email-otp/mfa-verify` | Public (One-time MFA ticket) | Validates authenticator TOTP or recovery code for MFA-enabled accounts. |
| `POST` | `/api/auth/email-otp/onboarding/complete` | Public (Onboarding ticket) | Creates passwordless `STUDENT` or `EMPLOYER` user after Terms & Privacy acceptance (`SUPER_ADMIN` blocked). |
| `POST` | `/api/auth/email-otp/onboarding/institution` | Public (Onboarding ticket) | Creates `INSTITUTION` application in `PENDING` status requiring document upload & Super Admin approval. |
| `POST` | `/api/auth/email-otp/reauth/request` | Bearer JWT | Sends step-up email OTP for passwordless users in **Account Security -> Connected Accounts**. |
| `POST` | `/api/auth/email-otp/reauth/verify` | Bearer JWT | Verifies step-up email OTP (+ TOTP if enrolled) to refresh `auth_time` recent-authentication window. |

---

## 3. Security Architecture

- **Keyed HMAC-SHA256 Storage:** Plaintext 6-digit OTPs are never returned by API responses, never stored in `email_otp_challenges`, and scrubbed (`[REDACTED]`) from `email_delivery_logs` immediately after SMTP dispatch. Verification hashes using `HMAC-SHA256(HMAC(EMAIL_OTP_PEPPER or SECRET_KEY, "certichain:email-otp-hmac-v1"), "{salt}:{email}:{otp}")` and `hmac.compare_digest`.
- **Rate Limits, Cooldowns & Anti-Enumeration:** Requests return identical status and messaging whether an email is registered or new; 60-second cooldowns apply symmetrically per email; 5 wrong attempts invalidate the challenge immediately (`HTTP 429`).
- **Fail-Closed Production Delivery:** When `APP_ENV=production`, disabled or failing SMTP returns `HTTP 503` and rolls back the challenge rather than simulating email verification.
- **No Unconfigured OAuth Clutter:** Public `/login` and `/register` pages display Google/Microsoft social buttons only when `enabled === true` on `GET /api/auth/oauth/providers`.

---

## 4. Architecture & Authentication Flow Diagram

```mermaid
sequenceDiagram
    actor User
    participant SPA as React Login / Register UI
    participant API as FastAPI /api/auth/email-otp
    participant DB as PostgreSQL 16 (0012)
    participant SMTP as Mailpit / Prod SMTP

    User->>SPA: Click Continue with Email & submit email
    SPA->>API: POST /api/auth/email-otp/request
    API->>DB: Enforce 60s cooldown, store keyed HMAC + salt (5m TTL)
    API->>SMTP: Deliver localized 6-digit OTP & scrub EmailDeliveryLog body
    API-->>SPA: Uniform response (expires_in=300s, cooldown=60s)
    User->>SPA: Enter 6 digits into auto-focus OTP boxes
    SPA->>API: POST /api/auth/email-otp/verify
    API->>DB: Validate HMAC (max 5 attempts) & consume challenge atomically
    alt New User
        API-->>SPA: flow_type=onboarding (one-time ticket, no User row yet)
        SPA->>User: Select Student/Employer/Institution + accept Terms & Privacy
        User->>SPA: Submit Onboarding -> Passwordless User Created -> Dashboard
    else Existing User with TOTP MFA
        API-->>SPA: flow_type=mfa -> POST /api/auth/email-otp/mfa-verify
        SPA->>API: Submit TOTP / Recovery Code -> JWT Session -> Dashboard
    else Existing User without TOTP
        API-->>SPA: flow_type=login -> CertiChain JWT & Refresh Token -> Dashboard
    end
```

---

## 5. Captured UI Screenshots & Verification Summary

- [phase15_login_light.png](screenshots/phase15_login_light.png) & [phase15_login_dark.png](screenshots/phase15_login_dark.png) — Clean public login hiding unconfigured Google/Microsoft buttons while displaying **Continue with Email** + `OR` divider.
- [phase15_login_ur_rtl.png](screenshots/phase15_login_ur_rtl.png) & [phase15_register_light.png](screenshots/phase15_register_light.png) — Urdu RTL **Continue with Email** layout and `/register` view.
- [phase15_email_request_light.png](screenshots/phase15_email_request_light.png) — Email address request form inside `/login`.
- [phase15_email_otp_entry_light.png](screenshots/phase15_email_otp_entry_light.png) & [phase15_email_otp_entry_dark.png](screenshots/phase15_email_otp_entry_dark.png) — 6-digit OTP auto-focus boxes, anti-enumeration notice, **Change email**, expiry hint, and resend cooldown in Light and Dark modes.
- [phase15_email_onboarding_light.png](screenshots/phase15_email_onboarding_light.png) — Role selection & policy acceptance onboarding after Email OTP verification.

### Verification Results
- **Backend (`pytest -v`):** **`66 passed`** across Phases 3–15 (including 10 Phase 15 Email OTP tests in [test_phase15_email_otp_authentication.py](../backend/tests/test_phase15_email_otp_authentication.py)), `ruff check app tests` (`All checks passed!`), `pip-audit` (`No known vulnerabilities found, 1 ignored`).
- **Frontend & Containers:** `vite build` (`2363 modules transformed`), `npm audit --omit=dev --audit-level=critical` (`found 0 vulnerabilities`), Trivy (`certichain-backend:ci` & `certichain-frontend:ci`: `0` Critical/High vulnerabilities).
- **Playwright E2E + Live Mailpit:** Verified real SMTP delivery to Mailpit, 10-language non-clipped UI, Urdu RTL, hidden unconfigured OAuth buttons, auto-focus 6-digit OTP entry, invalid OTP rejection, **Change email**, resend countdown, Student Email OTP onboarding + Student Academic Record linking (`Invited` -> `Linked`), and direct returning Institution sign-in.
- **Smart Contracts:** `npx hardhat compile` (`12` files), `solhint` (`0 errors`), `npx hardhat test` (`29 passing`), Slither (`0` High/Critical).
- **Remaining Configuration:** For live internet email delivery outside local Mailpit (`localhost:8025`), configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USE_TLS=true`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL` in production `.env`. Optional `EMAIL_OTP_PEPPER` may also be configured independently of `SECRET_KEY`.
