import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ShieldCheck, Mail, Lock, AlertCircle, ArrowRight, KeyRound } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../context/AuthContext'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'
import SocialAuthButtons from '../components/common/SocialAuthButtons'

const ROLE_DASHBOARD_PATH = {
  SUPER_ADMIN: '/dashboard/admin',
  INSTITUTION: '/dashboard/institution',
  STUDENT: '/dashboard/student',
  EMPLOYER: '/dashboard/employer',
}

export default function LoginPage() {
  const { t } = useTranslation(['auth', 'common'])
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [mfaRequired, setMfaRequired] = useState(false)
  const [totpCode, setTotpCode] = useState('')
  const [recoveryCode, setRecoveryCode] = useState('')
  const [useRecovery, setUseRecovery] = useState(false)
  const [errorMessage, setErrorMessage] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const { login, setPreviewRole } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()

  const handleSubmit = async (e) => {
    e.preventDefault()
    setErrorMessage('')
    if (!email.trim() || !password) {
      setErrorMessage(t('auth:errors.required'))
      return
    }

    setSubmitting(true)
    try {
      const user = await login(email.trim(), password, {
        totpCode: !useRecovery && totpCode.trim() ? totpCode.trim() : undefined,
        recoveryCode: useRecovery && recoveryCode.trim() ? recoveryCode.trim() : undefined,
      })
      const fallback = ROLE_DASHBOARD_PATH[user.role] || '/'
      const from = location.state?.from
      const target =
        from && (!from.startsWith('/dashboard/') || from.startsWith(fallback)) ? from : fallback
      navigate(target, { replace: true })
    } catch (err) {
      if (err?.status === 403 && String(err?.message || '').includes('MFA_REQUIRED')) {
        setMfaRequired(true)
        setErrorMessage(t('auth:login.mfaPrompt'))
      } else {
        setErrorMessage(err.message || t('auth:errors.genericFailure'))
      }
    } finally {
      setSubmitting(false)
    }
  }

  const openFuturePreview = (role, path) => {
    setPreviewRole(role)
    navigate(path)
  }

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-8 px-4 py-12 sm:px-6 lg:grid lg:grid-cols-12 lg:items-center lg:py-16">
      <div className="lg:col-span-6 space-y-6">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            <ShieldCheck className="h-4 w-4" />
            {t('auth:login.badge')}
          </div>
          <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900">{t('auth:login.title')}</h1>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{t('auth:login.subtitle')}</p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
            <KeyRound className="h-4 w-4 text-indigo-600" />
            {t('auth:login.repInvitePrompt')}
          </div>
          <Link
            to="/accept-invite"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600 hover:underline"
          >
            {t('auth:login.repInviteLink')} <ArrowRight className="h-3.5 w-3.5 rtl:rotate-180" />
          </Link>
        </div>

        <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-amber-900">
            {t('auth:login.previewTitle')}
          </p>
          <p className="mt-1 text-xs text-amber-800">{t('auth:login.previewHint')}</p>
          <div className="mt-2.5 grid grid-cols-2 gap-2.5">
            {[
              { label: t('common:roles.STUDENT'), role: 'STUDENT', path: '/dashboard/student' },
              { label: t('common:roles.EMPLOYER'), role: 'EMPLOYER', path: '/dashboard/employer' },
            ].map((item) => (
              <button
                key={item.role}
                type="button"
                onClick={() => openFuturePreview(item.role, item.path)}
                className="flex items-center justify-between rounded-xl border border-amber-200 bg-white px-3 py-2 text-xs font-semibold text-slate-800 hover:bg-amber-100/60"
              >
                <span className="truncate">{item.label}</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-amber-700 rtl:rotate-180" />
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="lg:col-span-6">
        <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 space-y-5">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="text-xl font-bold text-slate-900">{t('auth:login.title')}</h2>
              <p className="mt-1 text-xs text-slate-500">JWT • RBAC • PostgreSQL</p>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <ThemeSelector compact />
              <LanguageSelector compact />
            </div>
          </div>

          {errorMessage && (
            <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}

          <SocialAuthButtons
            redirectPath={location.state?.from || null}
            onError={(msg) => setErrorMessage(msg || '')}
          />

          <form onSubmit={handleSubmit} className="space-y-4">

          <div>
            <label className="block text-xs font-semibold text-slate-700">{t('auth:login.emailLabel')}</label>
            <div className="relative mt-1.5">
              <Mail className="absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={t('auth:login.emailPlaceholder')}
                className="w-full rounded-xl border border-slate-300 py-2.5 pe-4 ps-10 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                required
              />
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label htmlFor="login-password" className="block text-xs font-semibold text-slate-700">
                {t('auth:login.passwordLabel')}
              </label>
              <Link to="/forgot-password" className="text-xs font-semibold text-indigo-600 hover:underline">
                {t('auth:login.forgotPassword')}
              </Link>
            </div>
            <div className="relative mt-1.5">
              <Lock className="absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
              <input
                id="login-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={t('auth:login.passwordPlaceholder')}
                className="w-full rounded-xl border border-slate-300 py-2.5 pe-4 ps-10 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
                required
              />
            </div>
          </div>

          {mfaRequired && (
            <div className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-2.5">
              <div className="flex items-center justify-between">
                <label htmlFor="login-mfa" className="text-xs font-bold text-indigo-950">
                  {useRecovery ? t('auth:login.recoveryLabel') : t('auth:login.totpLabel')}
                </label>
                <button
                  type="button"
                  onClick={() => setUseRecovery((v) => !v)}
                  className="text-[11px] font-semibold text-indigo-700 underline"
                >
                  {useRecovery ? t('auth:login.totpLabel') : t('auth:login.recoveryLabel')}
                </button>
              </div>
              {useRecovery ? (
                <input
                  id="login-mfa"
                  type="text"
                  required
                  value={recoveryCode}
                  onChange={(e) => setRecoveryCode(e.target.value)}
                  placeholder={t('auth:login.recoveryPlaceholder')}
                  className="w-full rounded-xl border border-indigo-300 bg-white px-3 py-2 font-mono text-sm uppercase outline-none focus:border-indigo-600"
                />
              ) : (
                <input
                  id="login-mfa"
                  type="text"
                  required
                  maxLength={8}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder={t('auth:login.totpPlaceholder')}
                  className="w-full rounded-xl border border-indigo-300 bg-white px-3 py-2 font-mono text-sm outline-none focus:border-indigo-600"
                />
              )}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white shadow-xs transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {submitting ? t('auth:login.signingIn') : t('auth:login.submit')}
          </button>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-4 text-xs text-slate-600">
            <span>
              {t('auth:login.noAccount')}{' '}
              <Link to="/register" className="font-semibold text-indigo-600 hover:underline">
                {t('auth:login.registerStudentEmployer')}
              </Link>
            </span>
            <Link to="/register-institution" className="font-semibold text-indigo-600 hover:underline">
              {t('auth:login.registerInstitutionLink')} &rarr;
            </Link>
          </div>
          </form>
        </div>
      </div>
    </div>
  )
}
