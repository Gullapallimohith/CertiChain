# Phase 14 – Google & Microsoft OAuth 2.0 / OIDC Authentication & Setup Guide

> **Status:** Implemented locally and verified with mocked RSA-2048 OpenID Connect providers, Playwright E2E flows, and PostgreSQL persistence (`0011_phase14_oauth_identities`).  
> **Live Provider Testing Note:** Live Google and Microsoft authentication requires real OAuth credentials registered by the project owner in Google Cloud Console and Microsoft Entra ID. **Do not treat mocked CI tests as live external provider sign-off until real credentials are configured and verified.**

---

## 1. Architecture & Implemented OAuth Endpoints

CertiChain uses **backend-managed OAuth 2.0 Authorization Code Flow with PKCE (`S256`) and OpenID Connect (`openid profile email`)**, integrated with PostgreSQL (`user_oauth_identities`, `oauth_auth_states`, `oauth_pending_tickets`), FastAPI JWT/Refresh tokens, TOTP MFA, RBAC, and existing student/institution workflows.

### Exact Backend Callback URLs
Configure these exact redirect URIs in your Google Cloud and Microsoft Entra consoles:

- **Local Development:**
  - Google Callback URL: `http://localhost:8000/api/auth/oauth/google/callback`
  - Microsoft Callback URL: `http://localhost:8000/api/auth/oauth/microsoft/callback`
  - Authorized JavaScript Origin (Google): `http://localhost:5173` (and `http://localhost:8000` if needed)
- **Production Custom Domain (HTTPS):**
  - Google Callback URL: `https://<your-domain>/api/auth/oauth/google/callback`
  - Microsoft Callback URL: `https://<your-domain>/api/auth/oauth/microsoft/callback`
  - Authorized JavaScript Origin (Google): `https://<your-domain>`

### Implemented API Endpoints (`/api/auth/oauth/...` & `/api/auth/...`)

| Method | Path | Auth Required | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/auth/oauth/providers` | Public | Reports whether Google / Microsoft credentials are configured (`enabled: true/false`). |
| `POST` / `GET` | `/api/auth/oauth/{provider}/start` | Public | Initiates PKCE (`S256`), `state`, `nonce`, and CSRF cookie binding; returns or redirects to provider authorization URL. |
| `GET` | `/api/auth/oauth/{provider}/callback` | Public (Provider redirect) | Validates `state`, CSRF cookie, exchanges `code` + `code_verifier`, verifies RS256 OIDC `id_token` signature/issuer/audience/nonce/expiry, and redirects to `#ticket=...` on the frontend SPA (no JWTs in query params). |
| `POST` | `/api/auth/oauth/exchange` | Public (One-time ticket) | Atomically exchanges a callback ticket for a CertiChain session (`login`/`reauth`), rotated `mfa` challenge ticket, rotated `onboarding` profile ticket, or `link` confirmation. |
| `POST` | `/api/auth/oauth/mfa-verify` | Public (One-time MFA ticket) | Validates TOTP OTP or single-use recovery code when an OAuth-linked account (including Super Admin / Institution) has 2FA enabled. |
| `POST` | `/api/auth/oauth/onboarding/complete` | Public (Onboarding ticket) | Creates a new `STUDENT` or `EMPLOYER` user + `user_oauth_identities` row only after Terms & Privacy acceptance (`SUPER_ADMIN` blocked). |
| `POST` | `/api/auth/oauth/onboarding/institution` | Public (Onboarding ticket) | Creates an `INSTITUTION` account in `PENDING` (`can_issue_certificates=false`) for Super Admin review + document upload. |
| `GET` | `/api/auth/oauth/connections` | Bearer JWT | Lists Google/Microsoft connection status, connected email, timestamps, `has_password`, `auth_methods_count`, and recent-auth validity window. |
| `POST` | `/api/auth/oauth/{provider}/link/start` | Bearer JWT + Recent Auth | Starts PKCE linking flow bound to the authenticated user. |
| `POST` | `/api/auth/oauth/{provider}/reauth/start` | Bearer JWT | Re-verifies an already-connected provider to refresh the `auth_time` recent-auth window for passwordless users. |
| `DELETE` / `POST` | `/api/auth/oauth/{provider}` (`.../unlink`) | Bearer JWT + Recent Auth | Unlinks a provider while enforcing final-authentication-method protection (`CANNOT_REMOVE_LAST_AUTH_METHOD`). |
| `POST` | `/api/auth/reauthenticate` | Bearer JWT | Confirms current password (+ TOTP/recovery code if MFA enabled) to refresh `auth_time`. |
| `POST` | `/api/auth/set-password` | Bearer JWT + Recent Auth | Allows passwordless OAuth users to set an initial local password without weakening existing accounts. |

---

## 2. Google OAuth 2.0 & OIDC Setup Instructions

### Step 1: Create or Select a Google Cloud Project
1. Open [Google Cloud Console](https://console.cloud.google.com/).
2. Click the project selector in the top bar -> **New Project**.
3. Enter a project name (e.g., `CertiChain Auth`), select your organization/location if applicable, and click **Create**.
4. Make sure the new project is selected in the top bar.

### Step 2: Configure the Google Auth Platform / OAuth Consent Screen
1. Navigate to **Google Auth platform** -> **Branding** / **Audience** (or **APIs & Services** -> **OAuth consent screen**).
2. Choose **User Type**:
   - Select **External** to allow both personal `@gmail.com` accounts and Google Workspace accounts from any organization.
   - *(Select **Internal** only if restricting sign-in strictly to a single Google Workspace domain).*
3. Fill required App Information:
   - **App name:** `CertiChain`
   - **User support email:** your project admin email
   - **App domain / Privacy Policy / Terms links (production):** `https://<your-domain>/privacy` and `https://<your-domain>/terms`
   - **Developer contact information:** your admin email
4. Under **Data Access / Scopes**, ensure only standard non-sensitive OpenID Connect scopes are requested:
   - `openid`
   - `.../auth/userinfo.email`
   - `.../auth/userinfo.profile`
   *(CertiChain does not request Drive, Gmail, or sensitive scopes.)*

### Step 3: Google Testing-Mode Restrictions
- Newly created **External** OAuth apps start in **Testing** publishing status:
  - Only accounts explicitly added under **Audience -> Test users** (up to 100 Google accounts) can complete Google sign-in.
  - Unlisted users receive Google's `Error 403: access_denied` ("App has not completed the Google verification process").
  - To allow public sign-in for any Google user in production, complete Google's **Publishing Status -> Publish App** review with your verified custom domain, privacy policy, and terms pages.

### Step 4: Create Google OAuth Client Credentials
1. Navigate to **Clients** -> **Create Client** (or **Credentials** -> **Create Credentials** -> **OAuth client ID**).
2. Choose **Application type:** `Web application`.
3. **Name:** `CertiChain Web Backend`.
4. **Authorized JavaScript origins:**
   - Local development: `http://localhost:5173` and `http://127.0.0.1:5173`
   - Production: `https://<your-domain>`
5. **Authorized redirect URIs:**
   - Local development: `http://localhost:8000/api/auth/oauth/google/callback`
   - Production: `https://<your-domain>/api/auth/oauth/google/callback`
6. Click **Create** and copy:
   - **Client ID** -> `GOOGLE_CLIENT_ID`
   - **Client secret** -> `GOOGLE_CLIENT_SECRET`

---

## 3. Microsoft Entra ID (Identity Platform v2.0) Setup Instructions

### Step 1: Register an Application in Microsoft Entra
1. Open [Microsoft Entra Admin Center](https://entra.microsoft.com/) (or Azure Portal -> **Microsoft Entra ID**).
2. Go to **Identity** -> **Applications** -> **App registrations** -> **New registration**.
3. **Name:** `CertiChain`
4. **Supported account types** (select to support both personal and work/school accounts):
   - Choose **"Accounts in any organizational directory (Any Microsoft Entra ID tenant - Multitenant) and personal Microsoft accounts (e.g. Skype, Xbox)"** — corresponds to `MICROSOFT_TENANT=common`.
   - *(Optional alternatives: use `MICROSOFT_TENANT=organizations` for work/school only, `consumers` for personal Microsoft accounts only, or a specific Tenant GUID for single-institution restriction).*
5. **Redirect URI:**
   - Platform: **Web**
   - Local development URI: `http://localhost:8000/api/auth/oauth/microsoft/callback`
   - *(In production, add `https://<your-domain>/api/auth/oauth/microsoft/callback` under **Authentication -> Web -> Redirect URIs**.)*
6. Click **Register**.

### Step 2: Copy Application (Client) ID & Create Client Secret
1. On the **Overview** page, copy **Application (client) ID** -> `MICROSOFT_CLIENT_ID`.
2. Navigate to **Certificates & secrets** -> **Client secrets** -> **New client secret**.
3. Add a description (e.g., `certichain-local-dev`) and expiration period, then click **Add**.
4. Immediately copy the **Value** column (NOT the *Secret ID*!) -> `MICROSOFT_CLIENT_SECRET`.

### Step 3: Verify Token & API Permissions
1. Navigate to **API permissions** -> ensure Microsoft Graph delegated permissions `openid`, `profile`, `email` (and `User.Read` if defaulted) are listed.
2. Under **Token configuration** (optional, recommended): add optional ID token claim `email` / `xms_edov` so personal and organizational tenants consistently supply verified email metadata.

### Step 4: Microsoft Organizational Consent Restrictions
- CertiChain requests only basic OIDC scopes (`openid profile email`), which normally allow user self-consent.
- However, some universities or corporate Microsoft Entra tenants disable user consent globally (`"Need admin approval"`). In such organizations, a tenant IT administrator must approve the enterprise application (or grant admin consent) before work/school users from that tenant can sign in.
- Personal Microsoft accounts (`@outlook.com`, `@hotmail.com`, `@live.com`) are unaffected when `MICROSOFT_TENANT=common` or `consumers`.

---

## 4. Environment Configuration

### Local Development (`.env`, never committed)
Copy variables from [.env.example](../.env.example) into your local `.env`:

```env
GOOGLE_CLIENT_ID=your-google-client-id.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=your-google-client-secret
GOOGLE_REDIRECT_URI=http://localhost:8000/api/auth/oauth/google/callback

MICROSOFT_CLIENT_ID=your-microsoft-application-client-id
MICROSOFT_CLIENT_SECRET=your-microsoft-client-secret-value
MICROSOFT_REDIRECT_URI=http://localhost:8000/api/auth/oauth/microsoft/callback
MICROSOFT_TENANT=common

FRONTEND_URL=http://localhost:5173
BACKEND_URL=http://localhost:8000
```

Then restart the backend container so the environment variables load:
```powershell
docker compose up -d --build backend
```

### Custom-Domain Production Configuration (`environments/.env.production.example`)
In production behind [deploy/nginx/certichain.prod.conf](../deploy/nginx/certichain.prod.conf) with HTTPS TLS enabled:

```env
APP_ENV=production
CORS_ORIGINS=https://verify.your-institution.example
FRONTEND_BASE_URL=https://verify.your-institution.example
FRONTEND_URL=https://verify.your-institution.example
BACKEND_URL=https://verify.your-institution.example

GOOGLE_CLIENT_ID=<production-google-client-id>
GOOGLE_CLIENT_SECRET=<production-google-client-secret>
GOOGLE_REDIRECT_URI=https://verify.your-institution.example/api/auth/oauth/google/callback

MICROSOFT_CLIENT_ID=<production-microsoft-client-id>
MICROSOFT_CLIENT_SECRET=<production-microsoft-client-secret>
MICROSOFT_REDIRECT_URI=https://verify.your-institution.example/api/auth/oauth/microsoft/callback
MICROSOFT_TENANT=common
```

> `Settings.validate_production_configuration()` enforces that when `GOOGLE_CLIENT_ID` or `MICROSOFT_CLIENT_ID` is set in `APP_ENV=production`, the matching secret must be present and the redirect URI must use `https://`.

---

## 5. Security Guarantees & Account Linking Rules

- **No Automatic Email Merging:** Matching an external email address to an existing CertiChain account never auto-merges or grants login access; users must authenticate to the existing account and link providers in **Account Settings -> Connected Accounts**.
- **Stable Subject Matching:** Returning OAuth users match strictly on `(provider, provider_issuer, provider_subject)` — never by mutable email alone.
- **No Unnecessary Provider Token Storage:** CertiChain validates the OIDC `id_token` during callback and discards external `access_token`/`refresh_token` immediately.
- **No Secrets in URLs:** JWTs and provider tokens never appear in URL query strings; callback redirects carry only a single-use opaque ticket in the URL fragment (`#ticket=...`), exchanged via `POST /api/auth/oauth/exchange`.
- **RBAC & Governance:** Public OAuth onboarding can never create `SUPER_ADMIN` accounts; `INSTITUTION` OAuth registrations enter `PENDING` status and require supporting documents + Super Admin approval; `STUDENT` OAuth accounts require institutional registration number + single-use expiring verification token to link academic records.
- **Unconfigured Safety:** When credentials are blank, `GET /api/auth/oauth/providers` reports `enabled: false`, public `/login` & `/register` automatically hide unconfigured social buttons while keeping **Continue with Email** and password login visible (see [phase15-email-otp-authentication-guide.md](phase15-email-otp-authentication-guide.md)), Account Settings **Connected Accounts** reports not configured, and `/start` returns HTTP `503`.

---

## 6. End-User Guide & Verified UI Captures

1. **Sign-In & Registration (`Login` / `Register`):** Click **Continue with Google** or **Continue with Microsoft** (available across all 10 languages, Light/Dark/System themes, Urdu RTL, and mobile/tablet/desktop viewports), or use standard email and password below the **OR** divider.
2. **First-Time Social Onboarding (`/oauth/onboarding`):** New users confirm their full name, select **Student**, **Employer / Verifier**, or **Institution**, and accept CertiChain's Terms & Privacy Policy before any `users` row is created.
   - **Students** land directly in the **Student Wallet** and use **Link Academic Record** with their institutional registration number + single-use expiring verification token to switch their link status from `Invited` to `Linked` and unlock previously issued certificates.
   - **Institutions** complete the 4-step verification wizard (including supporting document uploads) and enter `PENDING` review for Super Admin approval.
3. **Account Settings -> Connected Accounts (`Language & Security` tab):** Users can link Google and/or Microsoft, view connected email addresses and login timestamps, set an initial local password for passwordless accounts, re-authenticate before sensitive changes, and disconnect a provider (while preventing removal of their final sign-in method).

### Captured Verification Screenshots
- [phase14_login_light.png](screenshots/phase14_login_light.png), [phase14_login_dark.png](screenshots/phase14_login_dark.png), & [phase14_login_unconfigured_dark.png](screenshots/phase14_login_unconfigured_dark.png) — Login screen with Google & Microsoft buttons + `OR` divider in Light, Dark, and unconfigured Dark modes.
- [phase14_login_ur_rtl.png](screenshots/phase14_login_ur_rtl.png) & [phase14_register_light.png](screenshots/phase14_register_light.png) — Urdu RTL social login layout and Registration screen.
- [phase14_onboarding_google.png](screenshots/phase14_onboarding_google.png) & [phase14_onboarding_microsoft_inst.png](screenshots/phase14_onboarding_microsoft_inst.png) — Google role selection/policy onboarding and Microsoft 4-step Institution onboarding.
- [phase14_connected_accounts_light.png](screenshots/phase14_connected_accounts_light.png) & [phase14_connected_accounts_dark.png](screenshots/phase14_connected_accounts_dark.png) — Connected Accounts management, single-method guard, and Set Local Password in Light/Dark modes.
- [phase14_student_link_record.png](screenshots/phase14_student_link_record.png) — Student Portal overview after linking `NSIT2026001` (`Linked` status + issued certificate).

### Automated & Security Verification Summary (Phase 14)
- **Backend (`pytest -v`):** `56 passed` (isolated PostgreSQL 16 + Alembic `0001 -> 0011_phase14_oauth_identities`, including 7 Phase 14 suites using ephemeral RSA-2048 JWKS mocks).
- **Backend Static/Vuln:** `ruff check app tests` (`All checks passed!`), `pip-audit -r requirements.txt --ignore-vuln GHSA-rr9w-vmjp-9cg9` (`No known vulnerabilities found`).
- **Frontend & Contracts:** `vite build` (`2363 modules transformed`), `npm audit --omit=dev --audit-level=critical` (`0 vulnerabilities`), `npx hardhat test` (`29 passing`), `npm run lint:sol` (`0` errors), Slither (`0` High/Critical).
- **Playwright E2E (Mocked OIDC HTTP Provider):** Verified unconfigured disabled state, Light/Dark/10 languages/Urdu RTL, responsive viewports (`390px`/`768px`/`1440px`), cancellation UI, Google Student onboarding, Student Academic Record linking (`Invited` -> `Linked`), Connected Accounts link/unlink/final-method guard, returning-user direct login, and Microsoft Institution onboarding.
- **Secret & Container Security:** Gitleaks (`14 commits scanned`, `0` leaks), Trivy (`certichain-backend:ci` & `certichain-frontend:ci`: `0` High/Critical).
- **Remaining Owner Action:** Supply real `GOOGLE_CLIENT_ID`/`SECRET` and `MICROSOFT_CLIENT_ID`/`SECRET` in `.env` and validate against live Google and Microsoft accounts (never commit real secrets).
