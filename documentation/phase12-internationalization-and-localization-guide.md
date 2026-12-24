# CertiChain – Phase 12: Offline Internationalization, Localization & Language Preference System

**Status:** Implemented and Verified (100% Offline, Zero External Translation APIs)

## 1. Supported Languages

CertiChain supports **10 languages** completely offline with local JSON catalogs and bundled open-source Noto fonts:

| Code | English Name | Native Name | Text Direction | `Intl` Locale | Receipt PDF Font Family |
| :--- | :--- | :--- | :---: | :--- | :--- |
| `en` | English *(Default / Fallback)* | English | `ltr` | `en-US` | `Noto Sans` |
| `hi` | Hindi | हिन्दी | `ltr` | `hi-IN` | `Noto Sans Devanagari` |
| `te` | Telugu | తెలుగు | `ltr` | `te-IN` | `Noto Sans Telugu` |
| `ta` | Tamil | தமிழ் | `ltr` | `ta-IN` | `Noto Sans Tamil` |
| `kn` | Kannada | ಕನ್ನಡ | `ltr` | `kn-IN` | `Noto Sans Kannada` |
| `ml` | Malayalam | മലയാളം | `ltr` | `ml-IN` | `Noto Sans Malayalam` |
| `mr` | Marathi | मराठी | `ltr` | `mr-IN` | `Noto Sans Devanagari` |
| `bn` | Bengali | বাংলা | `ltr` | `bn-IN` | `Noto Sans Bengali` |
| `gu` | Gujarati | ગુજરાતી | `ltr` | `gu-IN` | `Noto Sans Gujarati` |
| `ur` | Urdu | اردو | `rtl` | `ur-PK` | `Noto Sans Arabic` |

### Extensibility Architecture
- Supported language metadata lives in two synchronized declarative registries:
  - Frontend: [frontend/src/i18n/languages.js](../../frontend/src/i18n/languages.js)
  - Backend: [backend/app/i18n/languages.py](../../backend/app/i18n/languages.py)
- Adding a new language requires registering a metadata object (`code`, `name`, `native_name`, `dir`, `intl_locale`, `pdf_font_family`), adding matching locale JSON namespaces, and verifying parity across keys.

---

## 2. Frontend Localization Architecture

- **Libraries:** `i18next`, `react-i18next`, `i18next-browser-languagedetector`, JavaScript `Intl.DateTimeFormat` / `Intl.NumberFormat` ([formatIntl.js](../../frontend/src/utils/formatIntl.js)).
- **Offline Bundled Noto Fonts:** Installed via `@fontsource/noto-sans`, `@fontsource/noto-sans-devanagari`, `@fontsource/noto-sans-telugu`, `@fontsource/noto-sans-tamil`, `@fontsource/noto-sans-kannada`, `@fontsource/noto-sans-malayalam`, `@fontsource/noto-sans-bengali`, `@fontsource/noto-sans-gujarati`, `@fontsource/noto-sans-arabic`, and `@fontsource/noto-nastaliq-urdu` imported directly in [frontend/src/main.jsx](../../frontend/src/main.jsx). No Google Fonts CDN or external runtime requests are made.
- **Namespace Organization:** 50 JSON files across `frontend/src/locales/{en,hi,te,ta,kn,ml,mr,bn,gu,ur}/`:
  - `common.json`: navigation items, actions, roles, statuses, protected-route prompts, language selector labels.
  - `public.json`: Landing page, About CertiChain, Institution Directory, FAQ, Contact, Footer, and Privacy/Terms notices.
  - `auth.json`: Login, Student/Employer Registration, 4-Step Institution Registration, Forgot Password, Reset Password, Invitation Acceptance, and validation guidance.
  - `verify.json`: Public Verify 4-method tabs, Camera/Image QR scanner errors, Progress Stepper, Result Cards, and Receipt Validation page.
  - `dashboards.json`: Shared shell & Language Preferences Card, Account Security & TOTP MFA panel, and all 4 role dashboards (`SuperAdminDashboard`, `InstitutionDashboard`, `StudentDashboard`, `EmployerDashboard`) plus child governance/analytics/batch/legacy/revocation panels.

---

## 3. Global Language Selector & Preference Synchronization

- **Searchable `LanguageSelector` Component:** [LanguageSelector.jsx](../../frontend/src/components/common/LanguageSelector.jsx) features native script names, text-direction badges (`LTR`/`RTL`), live search input, checkmark indicator, keyboard navigation (`Escape`, arrow/tab focus), and ARIA attributes (`aria-haspopup="listbox"`, `role="option"`, `aria-selected`). Placed in:
  - Public Navbar & Mobile navigation drawer ([Navbar.jsx](../../frontend/src/components/common/Navbar.jsx))
  - Auth pages (`LoginPage`, `RegisterPage`, `InstitutionRegisterPage`, `ForgotPasswordPage`, `ResetPasswordPage`, `AcceptInvitePage`)
  - All 4 role dashboards ([DashboardLayout.jsx](../../frontend/src/layouts/DashboardLayout.jsx)) & [LanguagePreferencesCard.jsx](../../frontend/src/components/common/LanguagePreferencesCard.jsx) inside Account Security & Language tabs
- **Guest Preference Handling:** Detected from browser language on first visit, saved in `localStorage` (`certichain_lang`), falling back cleanly to `en` when unsupported.
- **Authenticated User Persistence (PostgreSQL):**
  - Alembic migration `0009_phase12_user_language` adds `users.preferred_language` (`VARCHAR(16)`, default `'en'`).
  - `GET /api/i18n/languages` exposes supported languages metadata.
  - `GET /api/users/me/preferences` and `PATCH /api/users/me/preferences` persist language changes immediately without logging out, synchronize across devices on login (`/api/auth/login`, `/api/auth/me`, `/api/auth/register`, `/api/auth/register-institution`), and emit `USER_LANGUAGE_UPDATED` audit log entries.
- **Zero Lost Form State:** Language changes update `i18next`, `document.documentElement.lang`, `document.documentElement.dir`, and API `X-CertiChain-Lang` headers dynamically in memory without page reload.

---

## 4. Right-to-Left (Urdu `ur`) Support

- Setting Urdu sets `dir="rtl"` and `lang="ur"` on `<html>`.
- [frontend/src/index.css](../../frontend/src/index.css) isolates technical cryptographic identifiers (`code`, `.font-mono`, `[data-ltr="true"]` such as SHA-256 digests, contract/wallet addresses, transaction hashes, Certificate IDs, email addresses, and URLs) as `direction: ltr; unicode-bidi: isolate;` so hashes never scramble in RTL paragraphs.
- Urdu Nastaliq headings receive generous vertical line height (`line-height: 1.85`) to prevent calligraphic ascender/descender clipping across mobile (`390px`) and desktop (`1440px`) viewports.

---

## 5. Multilingual & Bilingual Verification Receipt PDFs

- Backend endpoint `GET /api/verifications/public/receipts/{receipt_code}/pdf?lang=<code|auto>&mode=<selected|bilingual|english>` routes:
  - Default English (`lang=en`, `mode=selected|english`) -> deterministic ReportLab PDF (`CertiChain_Receipt_{code}.pdf`), preserving Phase 11 stream behavior.
  - Any regional/Urdu language (`hi, te, ta, kn, ml, mr, bn, gu, ur`) or `mode=bilingual` -> **WeasyPrint (`>=70.0`)** + Pango/HarfBuzz + `fonts-noto-core`, rendering complex Indic ligatures and true Urdu RTL layout cleanly onto A4 (`CertiChain_Receipt_{code}_{lang}.pdf`).
- Canonical HMAC-SHA256 receipt signing in [public_verify_service.py](../../backend/app/services/public_verify_service.py) / [verification_receipt_service.py](../../backend/app/services/verification_receipt_service.py) signs the immutable English snapshot BEFORE UI/receipt localization, guaranteeing receipt authenticity (`AUTHENTIC`) remains valid across all display/PDF languages.

---

## 6. Data Integrity & Security Boundaries

Switching interface languages **never** alters:
- Original student names, institution names, registration numbers, Certificate IDs, original PDFs, SHA-256 document digests, wallet addresses, transaction hashes, smart contract addresses, or blockchain state.
- Public verifications continue masking student names (`A**** K****`) identically regardless of language.
- Backend HTTP errors localize cleanly via `X-CertiChain-Lang` (`localized_http_exception_handler` + `X-CertiChain-Error-Code` header), notifications localize per user preference on retrieval without mutating stored audit text, and queued SMTP/Mailpit HTML emails support localized chrome + `dir="rtl"` for Urdu recipients.

---

## 7. Operational Disclosures & Limitations

- **Native-Speaker Terminology Review:** Translations across all 10 languages were authored offline without external paid APIs. Academic, regulatory, and legal terminology should be reviewed by qualified native speakers prior to formal institutional rollout. No translation certification is claimed.
- **QR Camera Access on Mobile Networks:** Live webcam/phone camera scanning operates on `localhost` and HTTPS origins; modern mobile browsers block `getUserMedia` camera access on plain unencrypted `http://<lan-ip>` addresses (users retain manual Certificate ID entry, PDF upload, and QR image file upload fallbacks).

---

## 8. Observed Verification Summary

- **Backend (`certichain_test` isolated PostgreSQL + live Anvil):** `46 passed` (`pytest -v`, covering Phases 3–12 including `test_phase12_i18n_and_receipts.py`), Alembic migration verified cleanly `base -> 0009_phase12_user_language`.
- **Lint & Dependency Audit:** `ruff check --select E4,E7,E9,F app tests` passed; `pip-audit -r requirements.txt --ignore-vuln GHSA-rr9w-vmjp-9cg9` found 0 unignored vulnerabilities.
- **Frontend:** `npm run build` succeeded cleanly (`6.98s`), `npm audit --omit=dev --audit-level=critical` reported `0 vulnerabilities`, `0` JSON parity mismatches across all 50 files, `0` unknown `t(...)` keys.
- **Smart Contracts:** `npx hardhat compile`, `solhint`, `npx hardhat test` (`29 passing`), and `slither` (`0` High/Critical findings) passed.
- **Security Scans:** `gitleaks` (`11` commits scanned, `0` leaks found) and `trivy` on `certichain-backend:ci` and `certichain-frontend:ci` (`0` CRITICAL/HIGH unfixed vulnerabilities) passed.
- **Playwright E2E (`mcr.microsoft.com/playwright:v1.50.0-noble`):** Verified all 10 languages (`en`–`ur`), `dir="rtl"`, zero horizontal overflow on desktop (`1440px`) and mobile (`390px`), `localStorage` persistence, in-flight form value preservation across language switches, live verification of `CC-2026-HIT2026-2F8CDF61`, WeasyPrint receipt PDF generation (`te`, `hi`, `ur`), online receipt validation, PostgreSQL `preferred_language` restore across logout/login on `admin@certichain.org`, zero console/page/HTTP `>=400` errors, and PNG conversion of bilingual receipt samples via `pdftoppm`.
