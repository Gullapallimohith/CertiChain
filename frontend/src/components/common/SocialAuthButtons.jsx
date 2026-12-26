import { useEffect, useState } from 'react'
import { AlertCircle, Loader2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import { normalizeLanguageCode } from '../../i18n/languages'
import { DEFAULT_THEME_MODE, THEME_STORAGE_KEY, normalizeThemeMode } from '../../context/ThemeContext'

export function GoogleMark({ className = 'h-4 w-4' }) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-8.97Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  )
}

export function MicrosoftMark({ className = 'h-4 w-4' }) {
  return (
    <svg className={className} viewBox="0 0 21 21" aria-hidden="true" focusable="false">
      <rect x="1" y="1" width="9" height="9" fill="#F25022" />
      <rect x="11" y="1" width="9" height="9" fill="#7FBA00" />
      <rect x="1" y="11" width="9" height="9" fill="#00A4EF" />
      <rect x="11" y="11" width="9" height="9" fill="#FFB900" />
    </svg>
  )
}

export default function SocialAuthButtons({ redirectPath = null, onError = null, showDivider = true }) {
  const { t, i18n } = useTranslation('auth')
  const [providers, setProviders] = useState(null)
  const [loadingProviders, setLoadingProviders] = useState(true)
  const [activeProvider, setActiveProvider] = useState('')
  const [localError, setLocalError] = useState('')

  useEffect(() => {
    let cancelled = false
    const fetchProviders = async () => {
      try {
        const { data } = await api.get('/auth/oauth/providers')
        if (!cancelled) setProviders(data)
      } catch {
        if (!cancelled) {
          setProviders({
            google: { provider: 'google', display_name: 'Google', enabled: false },
            microsoft: { provider: 'microsoft', display_name: 'Microsoft', enabled: false },
          })
        }
      } finally {
        if (!cancelled) setLoadingProviders(false)
      }
    }
    fetchProviders()
    return () => {
      cancelled = true
    }
  }, [])

  const startSocialLogin = async (providerKey) => {
    setLocalError('')
    onError?.('')
    setActiveProvider(providerKey)
    try {
      const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
      const activeTheme = normalizeThemeMode(
        typeof window !== 'undefined' ? window.localStorage.getItem(THEME_STORAGE_KEY) : null,
        DEFAULT_THEME_MODE,
      )
      const { data } = await api.post(
        `/auth/oauth/${providerKey}/start`,
        {
          redirect_path: redirectPath,
          preferred_language: activeLang,
          preferred_theme: activeTheme,
        },
        { withCredentials: true },
      )
      if (data?.authorization_url) {
        window.location.assign(data.authorization_url)
        return
      }
      throw new Error(t('oauth.errors.startFailed'))
    } catch (err) {
      const msg = err?.message || t('oauth.errors.startFailed')
      setLocalError(msg)
      onError?.(msg)
      setActiveProvider('')
    }
  }

  const googleEnabled = Boolean(providers?.google?.enabled)
  const microsoftEnabled = Boolean(providers?.microsoft?.enabled)
  const anyUnconfigured = !loadingProviders && (!googleEnabled || !microsoftEnabled)

  return (
    <div className="space-y-3" data-testid="social-auth-section">
      {localError && (
        <div
          role="alert"
          className="cc-error-text flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{localError}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
        <button
          type="button"
          disabled={loadingProviders || !googleEnabled || Boolean(activeProvider)}
          onClick={() => startSocialLogin('google')}
          data-testid="oauth-google-btn"
          aria-label={t('oauth.continueGoogle')}
          className="cc-btn-text inline-flex w-full items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-800 shadow-xs transition hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-slate-500 dark:hover:bg-slate-700"
        >
          {activeProvider === 'google' ? (
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-600 dark:text-indigo-400" />
          ) : (
            <GoogleMark className="h-4 w-4 shrink-0" />
          )}
          <span className="truncate">
            {activeProvider === 'google' ? t('oauth.redirectingGoogle') : t('oauth.continueGoogle')}
          </span>
          {!loadingProviders && !googleEnabled && (
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500 dark:bg-slate-700 dark:text-slate-300">
              {t('oauth.unavailableBadge')}
            </span>
          )}
        </button>

        <button
          type="button"
          disabled={loadingProviders || !microsoftEnabled || Boolean(activeProvider)}
          onClick={() => startSocialLogin('microsoft')}
          data-testid="oauth-microsoft-btn"
          aria-label={t('oauth.continueMicrosoft')}
          className="cc-btn-text inline-flex w-full items-center justify-center gap-2.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-800 shadow-xs transition hover:border-slate-400 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-slate-500 dark:hover:bg-slate-700"
        >
          {activeProvider === 'microsoft' ? (
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-indigo-600 dark:text-indigo-400" />
          ) : (
            <MicrosoftMark className="h-4 w-4 shrink-0" />
          )}
          <span className="truncate">
            {activeProvider === 'microsoft' ? t('oauth.redirectingMicrosoft') : t('oauth.continueMicrosoft')}
          </span>
          {!loadingProviders && !microsoftEnabled && (
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-medium text-slate-500 dark:bg-slate-700 dark:text-slate-300">
              {t('oauth.unavailableBadge')}
            </span>
          )}
        </button>
      </div>

      {anyUnconfigured && (
        <p className="text-center text-[11px] text-slate-500 dark:text-slate-400" data-testid="oauth-unconfigured-note">
          {t('oauth.notConfiguredHint')}
        </p>
      )}

      {showDivider && (
        <div className="relative flex items-center py-1" role="separator" aria-label={t('oauth.orDivider')}>
          <div className="grow border-t border-slate-200 dark:border-slate-700" />
          <span className="mx-3 shrink-0 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            {t('oauth.orDivider')}
          </span>
          <div className="grow border-t border-slate-200 dark:border-slate-700" />
        </div>
      )}
    </div>
  )
}
