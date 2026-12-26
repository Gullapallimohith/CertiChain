import { useState } from 'react'
import { Link } from 'react-router-dom'
import { UserPlus, AlertCircle, CheckCircle2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'
import SocialAuthButtons from '../components/common/SocialAuthButtons'
import { normalizeLanguageCode } from '../i18n/languages'

export default function RegisterPage() {
  const { t, i18n } = useTranslation(['auth', 'common'])
  const [form, setForm] = useState({
    fullName: '',
    email: '',
    role: 'STUDENT',
    password: '',
    confirmPassword: '',
  })
  const [notice, setNotice] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setNotice(null)
    if (form.password.length < 8) {
      setNotice({ type: 'error', text: t('auth:errors.passwordWeak') })
      return
    }
    if (!/[A-Za-z]/.test(form.password) || !/\d/.test(form.password)) {
      setNotice({ type: 'error', text: t('auth:errors.passwordWeak') })
      return
    }
    if (form.password !== form.confirmPassword) {
      setNotice({ type: 'error', text: t('auth:errors.passwordMismatch') })
      return
    }

    setSubmitting(true)
    try {
      await api.post('/auth/register', {
        full_name: form.fullName.trim(),
        email: form.email.trim(),
        role: form.role,
        password: form.password,
        preferred_language: normalizeLanguageCode(i18n.resolvedLanguage || i18n.language),
      })
      setNotice({
        type: 'success',
        text: t('auth:register.successMessage'),
      })
      setForm((f) => ({ ...f, password: '', confirmPassword: '' }))
    } catch (err) {
      setNotice({
        type: 'error',
        text: err.message || t('auth:errors.genericFailure'),
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-xl px-4 py-12 sm:px-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 space-y-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
              <UserPlus className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-slate-900">{t('auth:register.title')}</h1>
              <p className="text-xs text-slate-500">
                {t('auth:register.institutionPrompt')}{' '}
                <Link to="/register-institution" className="font-semibold text-indigo-600 underline">
                  {t('auth:register.institutionLink')}
                </Link>
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <ThemeSelector compact />
            <LanguageSelector compact />
          </div>
        </div>

        {notice && (
          <div
            className={`flex items-start gap-2.5 rounded-xl border p-3.5 text-xs ${
              notice.type === 'error'
                ? 'border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200'
                : 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200'
            }`}
          >
            {notice.type === 'success' ? (
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            )}
            <span>{notice.text}</span>
          </div>
        )}

        <SocialAuthButtons
          onError={(msg) => (msg ? setNotice({ type: 'error', text: msg }) : null)}
        />

        <form onSubmit={handleSubmit} className="space-y-4">

        <div>
          <label className="block text-xs font-semibold text-slate-700">{t('auth:register.accountTypeLabel')}</label>
          <div className="mt-1.5 grid grid-cols-2 gap-3">
            {[
              {
                value: 'STUDENT',
                title: t('auth:register.studentRoleTitle'),
                desc: t('auth:register.studentRoleDesc'),
              },
              {
                value: 'EMPLOYER',
                title: t('auth:register.employerRoleTitle'),
                desc: t('auth:register.employerRoleDesc'),
              },
            ].map((opt) => (
              <button
                key={opt.value}
                type="button"
                onClick={() => setForm((f) => ({ ...f, role: opt.value }))}
                className={`rounded-xl border p-3 text-start transition ${
                  form.role === opt.value
                    ? 'border-indigo-500 bg-indigo-50/70 ring-1 ring-indigo-500'
                    : 'border-slate-200 hover:bg-slate-50'
                }`}
              >
                <p className="text-sm font-semibold text-slate-900">{opt.title}</p>
                <p className="mt-0.5 text-[11px] text-slate-500">{opt.desc}</p>
              </button>
            ))}
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">{t('auth:register.fullNameLabel')}</label>
          <input
            type="text"
            required
            value={form.fullName}
            onChange={(e) => setForm((f) => ({ ...f, fullName: e.target.value }))}
            placeholder={t('auth:register.fullNamePlaceholder')}
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">{t('auth:register.emailLabel')}</label>
          <input
            type="email"
            required
            value={form.email}
            onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
            placeholder={t('auth:register.emailPlaceholder')}
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-slate-700">{t('auth:register.passwordLabel')}</label>
            <input
              type="password"
              required
              value={form.password}
              onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
              placeholder={t('auth:register.passwordHint')}
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700">
              {t('auth:register.confirmPasswordLabel')}
            </label>
            <input
              type="password"
              required
              value={form.confirmPassword}
              onChange={(e) => setForm((f) => ({ ...f, confirmPassword: e.target.value }))}
              placeholder="••••••••"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? t('auth:register.creating') : t('auth:register.submit')}
        </button>

        <p className="text-center text-xs text-slate-500">
          {t('auth:register.alreadyHaveAccount')}{' '}
          <Link to="/login" className="font-semibold text-indigo-600 hover:underline">
            {t('auth:register.signInLink')}
          </Link>
        </p>
        </form>
      </div>
    </div>
  )
}
