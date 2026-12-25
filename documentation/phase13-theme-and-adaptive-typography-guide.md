# CertiChain – Phase 13: Theme Management, Adaptive Multilingual Typography & UI Refinement

**Tagline:** One Platform. Every Certificate. Trusted Verification.

## 1. Overview

Phase 13 introduces a unified **Light Mode, Dark Mode, and OS-Synced System Mode** theme system backed by PostgreSQL user preference persistence (`users.preferred_theme`), zero-flash pre-paint boot initialization, responsive script-aware multilingual typography across all **10 supported languages**, and WCAG AA dark-mode contrast refinement across dashboards, verification banners, and Recharts analytics visualizations — without resetting data or altering certificate PDFs and SHA-256 digests.

---

## 2. Theme Management Architecture

### Design Palette & Surface Tokens

| Token Role | Light Mode | Dark Mode |
| --- | --- | --- |
| Primary Background (`--cc-bg`) | `#F8FAFC` | `#0B1120` |
| Secondary Surface (`--cc-bg-secondary`) | `#FFFFFF` | `#111827` |
| Card Container (`--cc-surface-card`) | `#FFFFFF` | `#162033` |
| Elevated Controls / Tooltips (`--cc-surface-elevated`) | `#F1F5F9` | `#1E293B` |
| Primary Ink (`--cc-text`) | `#0F172A` | `#F8FAFC` |
| Muted Secondary Ink (`--cc-text-secondary`) | `#475569` | `#94A3B8` |
| Border Hairline (`--cc-border`) | `#E2E8F0` | `#334155` |
| Primary Brand Accent | `#4F46E5` | `#818CF8` |
| Verified / Success | `#059669` / `#ECFDF5` | `#34D399` / `#022C22` |
| Error / Tampered / Revoked | `#DC2626` / `#FEF2F2` | `#F87171` / `#450A0A` |
| Warning / Pending | `#D97706` / `#FFFBEB` | `#FBBF24` / `#451A03` |

### Zero-Flash Pre-Paint Boot & React `ThemeContext`

- [frontend/index.html](../frontend/index.html) runs an inline pre-paint script before React hydration that reads `localStorage.certichain_theme` (`system` default) and `window.matchMedia('(prefers-color-scheme: dark)')`, setting `document.documentElement.classList` (`dark`/`light`), `dataset.theme`, `dataset.themeMode`, and `style.colorScheme` synchronously.
- [frontend/src/context/ThemeContext.jsx](../frontend/src/context/ThemeContext.jsx) exposes `themeMode` (`light` | `dark` | `system`), `resolvedTheme` (`light` | `dark`), `isDark`, and `setThemeMode()`. System Mode responds immediately to live OS color scheme `change` events.
- Theme changes remain strictly independent of `i18n.language` and never clear active form fields or interrupt authentication sessions.

### Theme Selector & PostgreSQL Persistence

- [frontend/src/components/common/ThemeSelector.jsx](../frontend/src/components/common/ThemeSelector.jsx) provides an accessible `Sun` / `Moon` / `Monitor` dropdown beside [LanguageSelector.jsx](../frontend/src/components/common/LanguageSelector.jsx) in:
  - Public navbar (desktop & mobile bars) and `DashboardLayout` header across all four RBAC dashboards.
  - Auth & recovery routes (`LoginPage`, `RegisterPage`, `InstitutionRegisterPage`, `ForgotPasswordPage`, `ResetPasswordPage`, `AcceptInvitePage`).
  - The **Appearance & Language Preferences** card (`LanguagePreferencesCard.jsx`) inside account settings.
- **Database Persistence (Non-Destructive):**
  - Alembic migration `0010_phase13_user_theme` adds `preferred_theme VARCHAR(16) NOT NULL DEFAULT 'system'` to `users`.
  - [backend/app/i18n/themes.py](../backend/app/i18n/themes.py) validates allowed modes (`light`, `dark`, `system`).
  - `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, and `GET / PATCH /api/users/me/preferences` accept/persist `preferred_theme` independently from `preferred_language`, emitting `USER_THEME_UPDATED` audit log events and localized `PREFERENCE_UNSUPPORTED_THEME` messages across all 10 backend catalogs.

---

## 3. Adaptive Multilingual Typography & Telugu Overlap Resolution

### Root Cause Diagnosed in Phase 12

In Phase 12, the Telugu landing hero rendered at `lg:text-6xl` (`60px`) with Tailwind `tracking-tight` (`-0.025em`) and tight `line-height: 1.0` inline across two accent spans, causing Telugu subjoined conjuncts and vowel signs (`క్రిప్టోగ్రఫీ ద్వారా నకిలీ రహితం`) to collide vertically between wrapped lines (`documentation/screenshots/phase12_lang_te.png`).

### Adaptive Per-Language CSS Token Matrix

[frontend/src/index.css](../frontend/src/index.css) uses CSS `clamp()` variables scoped cleanly via `html[lang="..."]` (`--cc-hero-size`, `--cc-hero-lh`, `--cc-page-size`, `--cc-section-size`, `--cc-heading-lh`, `--cc-body-lh`), removes negative letter-spacing globally on all non-English scripts (`html:not([lang="en"]) * { letter-spacing: normal }`), and stacks `.cc-hero-title` highlight spans cleanly:

| Language (`lang`) | Max Hero Size (`clamp`) | Measured `1440px` Hero Size | Hero Line Height (`ratio`) | Measured Body LH | Layout Direction |
| --- | --- | --- | --- | --- | --- |
| English (`en`) | `64px` | `60.48px` | `1.20` | `26.4px` | LTR |
| Hindi (`hi`) | `52px` | `51.84px` | `1.50` | `28.8px` | LTR |
| Marathi (`mr`) | `52px` | `51.84px` | `1.50` | `28.8px` | LTR |
| Telugu (`te`) | `48px` | `46.08px` | `1.58` | `29.12px` | LTR |
| Kannada (`kn`) | `48px` | `46.08px` | `1.56` | `29.12px` | LTR |
| Bengali (`bn`) | `48px` | `46.08px` | `1.56` | `29.12px` | LTR |
| Gujarati (`gu`) | `48px` | `46.08px` | `1.52` | `28.8px` | LTR |
| Tamil (`ta`) | `46px` | `43.2px` | `1.52` | `28.8px` | LTR |
| Malayalam (`ml`) | `46px` | `42.48px` | `1.62` | `29.6px` | LTR |
| Urdu (`ur`) | `46px` | `41.04px` | `2.02` | `31.2px` | **RTL** |

---

## 4. Verification Summary

- **PostgreSQL & Pytest:** Clean-schema `alembic upgrade head` (`0001` -> `0010_phase13_user_theme`) + **49/49 Pytest tests passed** against isolated `certichain_test`, including `tests/test_phase13_theme_preferences.py`.
- **Static & Security Checks:** `ruff` clean, `pip-audit` clean (`0` unignored findings, scoped ignore `GHSA-rr9w-vmjp-9cg9` for unfixed upstream `pillow 13.0.0`), `npm run build` + `npm audit --omit=dev` (`0` vulnerabilities), `828` locale keys verified across all 10 languages & 5 namespaces (`0` mismatches, `643/643` static `t(...)` references valid), Hardhat `29 passing`, `solhint` clean, `slither` `0` High/Critical, `gitleaks` clean across `12` commits, Trivy `0` CRITICAL/HIGH findings across `certichain-backend:p13` and `certichain-frontend:p13`.
- **Playwright Multi-Theme / Multi-Viewport / Script E2E:** Verified Light Mode, Dark Mode, OS-reactive System Mode, zero theme FOUC reload, all 10 languages, 7 viewports (`360px`..`1920px`, zero horizontal overflow), verification flow + PDF receipt generation for `CC-2026-HIT2026-2F8CDF61`, cross-device PostgreSQL `preferred_theme` sync, and visual inspection of screenshots in `documentation/screenshots/phase13_*.png`.
