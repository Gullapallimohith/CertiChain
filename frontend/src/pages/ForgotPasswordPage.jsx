import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Mail, ArrowLeft, CheckCircle2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'

export default function ForgotPasswordPage() {
  const { t } = useTranslation('auth')
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    setSubmitting(true)
    try {
      const { data } = await api.post('/auth/forgot-password', { email: email.trim() })
      setMessage(data.message || t('recovery.sentMsg'))
    } catch (err) {
      setError(err.message || t('errors.genericFailure'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-12 sm:py-16">
      <div className="mb-3 flex items-center justify-end gap-2">
        <ThemeSelector compact />
        <LanguageSelector compact />
      </div>
      <form onSubmit={handleSubmit} className="rounded-3xl border border-slate-200 bg-white p-7 shadow-sm dark:border-slate-700/80 dark:bg-[#162033] space-y-5">
        <div>
          <Link to="/login" className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:underline">
            <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" />
            {t('register.signInLink')}
          </Link>
          <h1 className="mt-3 text-xl font-bold text-slate-900">{t('recovery.forgotTitle')}</h1>
          <p className="mt-1 text-xs text-slate-500">{t('recovery.forgotSubtitle')}</p>
        </div>

        {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">{error}</div>}
        {message && (
          <div className="flex items-start gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{message}</span>
          </div>
        )}

        <div>
          <label className="block text-xs font-semibold text-slate-700">{t('login.emailLabel')}</label>
          <div className="relative mt-1.5">
            <Mail className="absolute start-3 top-3 h-4 w-4 text-slate-400" />
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t('login.emailPlaceholder')}
              className="w-full rounded-xl border border-slate-300 py-2.5 ps-10 pe-4 text-sm outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        <button
          type="submit"
          disabled={submitting}
          className="w-full rounded-xl bg-indigo-600 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
        >
          {submitting ? '...' : t('recovery.sendBtn')}
        </button>
      </form>
    </div>
  )
}
