import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, ArrowLeft, CheckCircle2, Loader2, Mail, RefreshCw, ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import { normalizeLanguageCode } from '../../i18n/languages'
import { DEFAULT_THEME_MODE, THEME_STORAGE_KEY, normalizeThemeMode } from '../../context/ThemeContext'

const ROLE_DASHBOARD_PATH = {
  SUPER_ADMIN: '/dashboard/admin',
  INSTITUTION: '/dashboard/institution',
  STUDENT: '/dashboard/student',
  EMPLOYER: '/dashboard/employer',
}

export function OtpDigitBoxes({ digits, onChange, disabled = false, testIdPrefix = 'email-otp-digit' }) {
  const { t } = useTranslation('auth')
  const inputRefs = useRef([])

  const updateAt = (index, val) => {
    const next = [...digits]
    next[index] = val
    onChange(next)
  }

  const handleChange = (index, e) => {
    const cleaned = e.target.value.replace(/\D/g, '')
    if (!cleaned) {
      updateAt(index, '')
      return
    }
    if (cleaned.length > 1) {
      const next = [...digits]
      for (let i = 0; i < cleaned.length && index + i < 6; i += 1) {
        next[index + i] = cleaned[i]
      }
      onChange(next)
      const targetIdx = Math.min(5, index + cleaned.length - 1)
      inputRefs.current[targetIdx]?.focus()
      return
    }
    updateAt(index, cleaned)
    if (index < 5) {
      inputRefs.current[index + 1]?.focus()
    }
  }

  const handleKeyDown = (index, e) => {
    if (e.key === 'Backspace') {
      if (digits[index]) {
        e.preventDefault()
        updateAt(index, '')
        return
      }
      if (index > 0) {
        e.preventDefault()
        const next = [...digits]
        next[index - 1] = ''
        onChange(next)
        inputRefs.current[index - 1]?.focus()
      }
    } else if (e.key === 'ArrowLeft' && index > 0) {
      e.preventDefault()
      inputRefs.current[index - 1]?.focus()
    } else if (e.key === 'ArrowRight' && index < 5) {
      e.preventDefault()
      inputRefs.current[index + 1]?.focus()
    }
  }

  const handlePaste = (e) => {
    const pasted = (e.clipboardData?.getData('text') || '').replace(/\D/g, '').slice(0, 6)
    if (!pasted) return
    e.preventDefault()
    const next = ['', '', '', '', '', '']
    for (let i = 0; i < pasted.length; i += 1) {
      next[i] = pasted[i]
    }
    onChange(next)
    inputRefs.current[Math.min(5, pasted.length - 1)]?.focus()
  }

  return (
    <div dir="ltr" data-ltr="true" className="grid grid-cols-6 gap-2 sm:gap-2.5">
      {[0, 1, 2, 3, 4, 5].map((idx) => (
        <input
          key={idx}
          ref={(el) => {
            inputRefs.current[idx] = el
          }}
          type="text"
          inputMode="numeric"
          pattern="[0-9]*"
          autoComplete={idx === 0 ? 'one-time-code' : 'off'}
          maxLength={6}
          disabled={disabled}
          value={digits[idx] || ''}
          onChange={(e) => handleChange(idx, e)}
          onKeyDown={(e) => handleKeyDown(idx, e)}
          onPaste={handlePaste}
          aria-label={t('emailOtp.digitAria', { index: idx + 1 })}
          data-testid={`${testIdPrefix}-${idx}`}
          className="h-11 w-full min-w-0 rounded-xl border border-slate-300 bg-white text-center font-mono text-base font-bold text-slate-900 shadow-xs outline-none transition focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/30 disabled:opacity-60 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 sm:h-12 sm:text-lg"
        />
      ))}
    </div>
  )
}

export default function EmailOtpAuthSection({ redirectPath = null, onError = null, onExpandedChange = null }) {
  const { t, i18n } = useTranslation(['auth', 'common'])
  const { applySessionTokens } = useAuth()
  const navigate = useNavigate()

  const [step, setStep] = useState('idle') // 'idle' | 'email' | 'otp' | 'mfa'
  const [email, setEmail] = useState('')
  const [digits, setDigits] = useState(['', '', '', '', '', ''])
  const [sending, setSending] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [cooldown, setCooldown] = useState(0)
  const [localError, setLocalError] = useState('')
  const [infoMsg, setInfoMsg] = useState('')

  const [mfaTicket, setMfaTicket] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [recoveryCode, setRecoveryCode] = useState('')
  const [useRecovery, setUseRecovery] = useState(false)

  useEffect(() => {
    onExpandedChange?.(step !== 'idle')
  }, [step, onExpandedChange])

  useEffect(() => {
    if (cooldown <= 0) return undefined
    const timer = window.setInterval(() => {
      setCooldown((prev) => (prev <= 1 ? 0 : prev - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [cooldown])

  const resetMessages = () => {
    setLocalError('')
    setInfoMsg('')
    onError?.('')
  }

  const handleRequestOtp = async (e) => {
    e?.preventDefault?.()
    resetMessages()
    const normalized = email.trim().toLowerCase()
    if (!normalized || !normalized.includes('@')) {
      setLocalError(t('auth:errors.invalidEmail'))
      return
    }
    setSending(true)
    try {
      const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
      const activeTheme = normalizeThemeMode(
        typeof window !== 'undefined' ? window.localStorage.getItem(THEME_STORAGE_KEY) : null,
        DEFAULT_THEME_MODE,
      )
      const { data } = await api.post('/auth/email-otp/request', {
        email: normalized,
        preferred_language: activeLang,
        preferred_theme: activeTheme,
      })
      setEmail(normalized)
      setDigits(['', '', '', '', '', ''])
      setCooldown(Number(data?.cooldown_seconds || 60))
      setInfoMsg(t('auth:emailOtp.codeSentBanner', { email: normalized }))
      setStep('otp')
    } catch (err) {
      setLocalError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setSending(false)
    }
  }

  const handleVerifyOtp = async (e) => {
    e.preventDefault()
    resetMessages()
    const code = digits.join('')
    if (!/^\d{6}$/.test(code)) {
      setLocalError(t('auth:emailOtp.enterSixDigits'))
      return
    }
    setVerifying(true)
    try {
      const { data } = await api.post('/auth/email-otp/verify', {
        email: email.trim().toLowerCase(),
        otp_code: code,
        redirect_path: redirectPath,
      })

      if (data.flow_type === 'onboarding' && data.onboarding_profile) {
        navigate('/auth/onboarding', {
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
        setStep('mfa')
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

      setLocalError(t('auth:errors.genericFailure'))
    } catch (err) {
      setLocalError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setVerifying(false)
    }
  }

  const handleVerifyMfa = async (e) => {
    e.preventDefault()
    resetMessages()
    setVerifying(true)
    try {
      const { data } = await api.post('/auth/email-otp/mfa-verify', {
        ticket: mfaTicket,
        totp_code: !useRecovery && totpCode.trim() ? totpCode.trim() : null,
        recovery_code: useRecovery && recoveryCode.trim() ? recoveryCode.trim() : null,
      })
      const user = await applySessionTokens(data)
      const fallback = ROLE_DASHBOARD_PATH[user?.role] || '/'
      navigate(fallback, { replace: true })
    } catch (err) {
      setLocalError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setVerifying(false)
    }
  }

  if (step === 'idle') {
    return (
      <button
        type="button"
        onClick={() => {
          resetMessages()
          setStep('email')
        }}
        data-testid="email-otp-open-btn"
        aria-label={t('auth:emailOtp.continueEmail')}
        className="cc-btn-text inline-flex w-full items-center justify-center gap-2.5 rounded-xl border border-indigo-200 bg-indigo-50/70 px-4 py-2.5 text-[13px] font-semibold text-indigo-900 shadow-xs transition hover:border-indigo-300 hover:bg-indigo-100/80 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 dark:border-indigo-500/40 dark:bg-indigo-950/50 dark:text-indigo-200 dark:hover:border-indigo-400 dark:hover:bg-indigo-950/80"
      >
        <Mail className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
        <span className="leading-snug text-center">{t('auth:emailOtp.continueEmail')}</span>
      </button>
    )
  }

  return (
    <div
      className="rounded-2xl border border-indigo-200 bg-slate-50/80 p-4 dark:border-indigo-500/40 dark:bg-slate-800/70 space-y-4"
      data-testid="email-otp-panel"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-indigo-100 text-indigo-700 dark:bg-indigo-950/80 dark:text-indigo-300">
            {step === 'mfa' ? <ShieldCheck className="h-4 w-4" /> : <Mail className="h-4 w-4" />}
          </div>
          <div>
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
              {step === 'mfa'
                ? t('auth:oauth.mfaTitle')
                : step === 'otp'
                  ? t('auth:emailOtp.verifyTitle')
                  : t('auth:emailOtp.requestTitle')}
            </h3>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              {step === 'mfa'
                ? t('auth:login.mfaPrompt')
                : step === 'otp'
                  ? t('auth:emailOtp.verifySubtitle')
                  : t('auth:emailOtp.requestSubtitle')}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => {
            resetMessages()
            setStep('idle')
          }}
          data-testid="email-otp-back-btn"
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-700"
        >
          <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" />
          {t('common:actions.back')}
        </button>
      </div>

      {localError && (
        <div
          role="alert"
          data-testid="email-otp-error"
          className="cc-error-text flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{localError}</span>
        </div>
      )}

      {infoMsg && step === 'otp' && !localError && (
        <div
          className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200"
          data-testid="email-otp-sent-notice"
        >
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{infoMsg}</span>
        </div>
      )}

      {step === 'email' && (
        <form onSubmit={handleRequestOtp} className="space-y-3" data-testid="email-otp-email-form">
          <div>
            <label htmlFor="email-otp-input" className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
              {t('auth:login.emailLabel')}
            </label>
            <input
              id="email-otp-input"
              type="email"
              required
              autoFocus
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t('auth:login.emailPlaceholder')}
              data-testid="email-otp-email-input"
              className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/30 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>

          <button
            type="submit"
            disabled={sending}
            data-testid="email-otp-send-btn"
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {sending && <Loader2 className="h-4 w-4 animate-spin" />}
            {sending ? t('auth:emailOtp.sendingBtn') : t('auth:emailOtp.sendBtn')}
          </button>
        </form>
      )}

      {step === 'otp' && (
        <form onSubmit={handleVerifyOtp} className="space-y-4" data-testid="email-otp-verify-form">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs dark:border-slate-700 dark:bg-slate-900/70">
            <span className="truncate font-semibold text-slate-800 dark:text-slate-100" data-ltr="true">
              {email}
            </span>
            <button
              type="button"
              onClick={() => {
                resetMessages()
                setDigits(['', '', '', '', '', ''])
                setStep('email')
              }}
              data-testid="email-otp-change-email-btn"
              className="font-semibold text-indigo-600 underline hover:text-indigo-700 dark:text-indigo-400"
            >
              {t('auth:emailOtp.changeEmailBtn')}
            </button>
          </div>

          <div className="space-y-2">
            <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
              {t('auth:emailOtp.codeLabel')}
            </label>
            <OtpDigitBoxes digits={digits} onChange={setDigits} disabled={verifying} />
            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 dark:text-slate-400">
              <span>{t('auth:emailOtp.expiryHint')}</span>
              {cooldown > 0 ? (
                <span data-testid="email-otp-cooldown-label">
                  {t('auth:emailOtp.resendCooldown', { seconds: cooldown })}
                </span>
              ) : (
                <button
                  type="button"
                  disabled={sending}
                  onClick={handleRequestOtp}
                  data-testid="email-otp-resend-btn"
                  className="inline-flex items-center gap-1 font-semibold text-indigo-600 underline disabled:opacity-50 dark:text-indigo-400"
                >
                  <RefreshCw className={`h-3 w-3 ${sending ? 'animate-spin' : ''}`} />
                  {t('auth:emailOtp.resendBtn')}
                </button>
              )}
            </div>
          </div>

          <button
            type="submit"
            disabled={verifying || digits.join('').length < 6}
            data-testid="email-otp-verify-btn"
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {verifying && <Loader2 className="h-4 w-4 animate-spin" />}
            {verifying ? t('auth:emailOtp.verifyingBtn') : t('auth:emailOtp.verifyBtn')}
          </button>
        </form>
      )}

      {step === 'mfa' && (
        <form onSubmit={handleVerifyMfa} className="space-y-3" data-testid="email-otp-mfa-form">
          <div className="flex items-center justify-between">
            <label htmlFor="email-otp-mfa-input" className="text-xs font-semibold text-slate-700 dark:text-slate-200">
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
              id="email-otp-mfa-input"
              type="text"
              required
              value={recoveryCode}
              onChange={(e) => setRecoveryCode(e.target.value)}
              placeholder={t('auth:login.recoveryPlaceholder')}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 font-mono text-sm uppercase dark:border-slate-600 dark:bg-slate-800"
            />
          ) : (
            <input
              id="email-otp-mfa-input"
              type="text"
              required
              maxLength={8}
              value={totpCode}
              onChange={(e) => setTotpCode(e.target.value)}
              placeholder={t('auth:login.totpPlaceholder')}
              className="w-full rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 font-mono text-sm dark:border-slate-600 dark:bg-slate-800"
            />
          )}

          <button
            type="submit"
            disabled={verifying}
            data-testid="email-otp-mfa-submit"
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {verifying && <Loader2 className="h-4 w-4 animate-spin" />}
            {verifying ? t('auth:login.signingIn') : t('auth:oauth.verifyMfaBtn')}
          </button>
        </form>
      )}
    </div>
  )
}
