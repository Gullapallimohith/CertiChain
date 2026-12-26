import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, CheckCircle2, Loader2, ShieldAlert, ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import { useAuth } from '../context/AuthContext'
import { GoogleMark, MicrosoftMark } from '../components/common/SocialAuthButtons'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'

const ROLE_DASHBOARD_PATH = {
  SUPER_ADMIN: '/dashboard/admin',
  INSTITUTION: '/dashboard/institution',
  STUDENT: '/dashboard/student',
  EMPLOYER: '/dashboard/employer',
}

// Guard against React 18 StrictMode double effect execution in dev consuming single-use tickets twice.
const inflightExchangeCache = new Map()

function exchangeTicketOnce(ticket) {
  if (!inflightExchangeCache.has(ticket)) {
    const req = api.post('/auth/oauth/exchange', { ticket }, { withCredentials: true }).then((res) => res.data)
    inflightExchangeCache.set(ticket, req)
  }
  return inflightExchangeCache.get(ticket)
}

function parseHashFragment() {
  if (typeof window === 'undefined') return {}
  const raw = window.location.hash.replace(/^#/, '')
  const params = new URLSearchParams(raw)
  return {
    ticket: params.get('ticket') || '',
    flow: params.get('flow') || '',
    error: params.get('error') || '',
    provider: params.get('provider') || '',
  }
}

export default function OAuthCallbackPage() {
  const { t } = useTranslation(['auth', 'common'])
  const { applySessionTokens, refreshSession, authenticatedUser } = useAuth()
  const navigate = useNavigate()

  const [initialHash] = useState(() => parseHashFragment())
  const [status, setStatus] = useState(() => (initialHash.error ? 'error' : initialHash.ticket ? 'loading' : 'error'))
  const [errorCode, setErrorCode] = useState(() => initialHash.error || (initialHash.ticket ? '' : 'oauth_missing_ticket'))
  const [errorDetail, setErrorDetail] = useState('')
  const [provider, setProvider] = useState(() => initialHash.provider || '')
  const [mfaTicket, setMfaTicket] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [recoveryCode, setRecoveryCode] = useState('')
  const [useRecovery, setUseRecovery] = useState(false)
  const [verifyingMfa, setVerifyingMfa] = useState(false)

  useEffect(() => {
    if (typeof window !== 'undefined' && window.location.hash) {
      window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}`)
    }
    if (initialHash.error || !initialHash.ticket) {
      return
    }

    let cancelled = false
    const processTicket = async () => {
      try {
        const data = await exchangeTicketOnce(initialHash.ticket)
        if (cancelled) return
        setProvider(data.provider || initialHash.provider || '')

        if (data.flow_type === 'onboarding' && data.onboarding_profile) {
          navigate('/oauth/onboarding', {
            replace: true,
            state: {
              onboardingProfile: data.onboarding_profile,
              onboardingTicket: data.mfa_ticket,
            },
          })
          return
        }

        if (data.flow_type === 'mfa' && data.mfa_ticket) {
          setMfaTicket(data.mfa_ticket)
          setStatus('mfa')
          return
        }

        if (data.flow_type === 'link') {
          await refreshSession()
          const roleDash = ROLE_DASHBOARD_PATH[data.user?.role || authenticatedUser?.role] || '/'
          setStatus('linked')
          setTimeout(() => {
            navigate(`${roleDash}?tab=security`, {
              replace: true,
              state: { oauthNotice: data.message || '' },
            })
          }, 900)
          return
        }

        if (data.flow_type === 'reauth' && data.access_token) {
          const user = await applySessionTokens(data)
          const roleDash = ROLE_DASHBOARD_PATH[user?.role] || '/'
          navigate(`${roleDash}?tab=security`, { replace: true })
          return
        }

        if (data.access_token) {
          const user = await applySessionTokens(data)
          const fallback = ROLE_DASHBOARD_PATH[user?.role] || '/'
          const safeTarget =
            data.redirect_path && (!data.redirect_path.startsWith('/dashboard/') || data.redirect_path.startsWith(fallback))
              ? data.redirect_path
              : fallback
          navigate(safeTarget, { replace: true })
          return
        }

        setStatus('error')
        setErrorCode('oauth_exchange_failed')
      } catch (err) {
        if (cancelled) return
        setStatus('error')
        setErrorCode('oauth_exchange_failed')
        setErrorDetail(err?.message || '')
      }
    }

    processTicket()
    return () => {
      cancelled = true
    }
  }, [initialHash, applySessionTokens, refreshSession, navigate, authenticatedUser])

  const localizedErrorMessage = useMemo(() => {
    if (errorDetail) return errorDetail
    const key = `auth:oauth.errors.${errorCode}`
    const translated = t(key, { defaultValue: '' })
    return translated || t('auth:oauth.errors.generic')
  }, [errorCode, errorDetail, t])

  const handleMfaSubmit = async (e) => {
    e.preventDefault()
    setErrorDetail('')
    setVerifyingMfa(true)
    try {
      const { data } = await api.post('/auth/oauth/mfa-verify', {
        ticket: mfaTicket,
        totp_code: !useRecovery && totpCode.trim() ? totpCode.trim() : null,
        recovery_code: useRecovery && recoveryCode.trim() ? recoveryCode.trim() : null,
      })
      const user = await applySessionTokens(data)
      const target = ROLE_DASHBOARD_PATH[user?.role] || '/'
      navigate(target, { replace: true })
    } catch (err) {
      setErrorDetail(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setVerifyingMfa(false)
    }
  }

  const ProviderIcon = provider === 'microsoft' ? MicrosoftMark : GoogleMark

  return (
    <div className="mx-auto max-w-lg px-4 py-14 sm:px-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-700 dark:bg-[#162033] sm:p-8 space-y-6">
        <div className="flex items-center justify-between gap-3">
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
            {provider ? <ProviderIcon className="h-3.5 w-3.5" /> : <ShieldCheck className="h-3.5 w-3.5" />}
            <span>{t('auth:oauth.callbackBadge')}</span>
          </div>
          <div className="flex items-center gap-2">
            <ThemeSelector compact />
            <LanguageSelector compact />
          </div>
        </div>

        {status === 'loading' && (
          <div className="py-8 text-center space-y-3" data-testid="oauth-callback-loading">
            <Loader2 className="mx-auto h-8 w-8 animate-spin text-indigo-600 dark:text-indigo-400" />
            <h1 className="cc-card-title font-bold text-slate-900 dark:text-slate-100">
              {t('auth:oauth.completingTitle')}
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">{t('auth:oauth.completingSubtitle')}</p>
          </div>
        )}

        {status === 'linked' && (
          <div className="py-6 text-center space-y-3" data-testid="oauth-callback-linked">
            <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-600 dark:text-emerald-400" />
            <h1 className="cc-card-title font-bold text-slate-900 dark:text-slate-100">
              {t('auth:oauth.linkedSuccessTitle')}
            </h1>
            <p className="text-xs text-slate-600 dark:text-slate-300">{t('auth:oauth.linkedSuccessBody')}</p>
          </div>
        )}

        {status === 'mfa' && (
          <form onSubmit={handleMfaSubmit} className="space-y-4" data-testid="oauth-mfa-form">
            <div className="space-y-1">
              <h1 className="cc-page-title font-bold text-slate-900 dark:text-slate-100">
                {t('auth:oauth.mfaTitle')}
              </h1>
              <p className="text-xs text-slate-600 dark:text-slate-300">{t('auth:login.mfaPrompt')}</p>
            </div>

            {errorDetail && (
              <div className="cc-error-text flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{errorDetail}</span>
              </div>
            )}

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <label htmlFor="oauth-mfa-input" className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                  {useRecovery ? t('auth:login.recoveryLabel') : t('auth:login.totpLabel')}
                </label>
                <button
                  type="button"
                  onClick={() => setUseRecovery((v) => !v)}
                  className="text-[11px] font-semibold text-indigo-600 underline dark:text-indigo-400"
                >
                  {useRecovery ? t('auth:login.totpLabel') : t('auth:login.recoveryLabel')}
                </button>
              </div>
              {useRecovery ? (
                <input
                  id="oauth-mfa-input"
                  type="text"
                  required
                  value={recoveryCode}
                  onChange={(e) => setRecoveryCode(e.target.value)}
                  placeholder={t('auth:login.recoveryPlaceholder')}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 font-mono text-sm uppercase dark:border-slate-600 dark:bg-slate-800"
                />
              ) : (
                <input
                  id="oauth-mfa-input"
                  type="text"
                  required
                  maxLength={8}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder={t('auth:login.totpPlaceholder')}
                  className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 font-mono text-sm dark:border-slate-600 dark:bg-slate-800"
                />
              )}
            </div>

            <button
              type="submit"
              disabled={verifyingMfa}
              className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {verifyingMfa ? t('auth:login.signingIn') : t('auth:oauth.verifyMfaBtn')}
            </button>
          </form>
        )}

        {status === 'error' && (
          <div className="space-y-4" data-testid="oauth-callback-error">
            <div className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-900 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400" />
              <div className="space-y-1">
                <p className="font-bold">
                  {errorCode === 'oauth_cancelled'
                    ? t('auth:oauth.cancelledHeading')
                    : errorCode === 'oauth_existing_account_link_required'
                      ? t('auth:oauth.existingAccountHeading')
                      : t('auth:oauth.failedHeading')}
                </p>
                <p className="cc-error-text leading-relaxed">{localizedErrorMessage}</p>
              </div>
            </div>

            <div className="flex flex-wrap gap-2.5">
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" />
                {t('auth:oauth.backToLogin')}
              </Link>
              {authenticatedUser && (
                <Link
                  to={`${ROLE_DASHBOARD_PATH[authenticatedUser.role] || '/'}?tab=security`}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800"
                >
                  {t('auth:oauth.backToSecurity')}
                </Link>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
