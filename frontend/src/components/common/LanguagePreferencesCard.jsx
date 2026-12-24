import { useEffect, useState } from 'react'
import { CheckCircle2, Globe, Languages, AlertCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { SUPPORTED_LANGUAGES, getLanguageMeta, normalizeLanguageCode } from '../../i18n/languages'
import { useAuth } from '../../context/AuthContext'
import { formatLocalizedDateTime, formatLocalizedNumber } from '../../utils/formatIntl'

export default function LanguagePreferencesCard() {
  const { t, i18n } = useTranslation('dashboards')
  const { isAuthenticated, authenticatedUser, updatePreferredLanguage } = useAuth()
  const activeCode = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const [selected, setSelected] = useState(activeCode)
  const [saving, setSaving] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    setSelected(activeCode)
  }, [activeCode])

  const selectedMeta = getLanguageMeta(selected)

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setFeedback('')
    setError('')
    try {
      await updatePreferredLanguage(selected)
      setFeedback(
        isAuthenticated ? t('shell.languagePrefs.savedDb') : t('shell.languagePrefs.savedLocal'),
      )
    } catch (err) {
      setError(err?.message || t('shell.languagePrefs.errorSaving'))
    } finally {
      setSaving(false)
    }
  }

  const handleQuickSwitch = async (nextCode) => {
    setSelected(nextCode)
    setFeedback('')
    setError('')
    try {
      await updatePreferredLanguage(nextCode)
      setFeedback(
        isAuthenticated ? t('shell.languagePrefs.savedDb') : t('shell.languagePrefs.savedLocal'),
      )
    } catch (err) {
      setError(err?.message || t('shell.languagePrefs.errorSaving'))
    }
  }

  return (
    <div
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5"
      data-testid="language-preferences-card"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
            <Languages className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-slate-900">{t('shell.languagePrefs.title')}</h2>
            <p className="text-xs text-slate-500">{t('shell.languagePrefs.subtitle')}</p>
          </div>
        </div>

        <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700">
          <Globe className="h-3.5 w-3.5 text-indigo-600" />
          {t('shell.languagePrefs.directionLabel')}:{' '}
          <span className="font-mono uppercase">
            {selectedMeta.dir === 'rtl' ? t('shell.languagePrefs.rtlValue') : t('shell.languagePrefs.ltrValue')}
          </span>
        </span>
      </div>

      {feedback && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700" />
          <span>{feedback}</span>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-900">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-700" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSave} className="space-y-4">
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
          {SUPPORTED_LANGUAGES.map((lang) => {
            const active = selected === lang.code
            return (
              <button
                key={lang.code}
                type="button"
                onClick={() => handleQuickSwitch(lang.code)}
                data-testid={`pref-lang-${lang.code}`}
                className={`rounded-xl border px-3 py-2.5 text-start transition ${
                  active
                    ? 'border-indigo-600 bg-indigo-50/90 text-indigo-950 shadow-xs ring-1 ring-indigo-600'
                    : 'border-slate-200 bg-slate-50/60 text-slate-700 hover:border-indigo-200 hover:bg-white'
                }`}
              >
                <div className="text-sm font-bold leading-tight">{lang.nativeName}</div>
                <div className="mt-0.5 text-[11px] text-slate-500">
                  {lang.name} • {lang.dir.toUpperCase()}
                </div>
              </button>
            )
          })}
        </div>

        <div className="flex flex-col gap-3 rounded-xl border border-slate-100 bg-slate-50 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1 text-xs">
            <p className="font-semibold text-slate-700">{t('shell.languagePrefs.samplePreview')}</p>
            <p className="text-slate-600" data-testid="intl-sample-preview">
              {formatLocalizedDateTime(new Date('2026-12-24T10:30:00Z'), selected, { utc: true })} •{' '}
              {formatLocalizedNumber(12485, selected)}
            </p>
            {authenticatedUser?.preferredLanguage && (
              <p className="text-[11px] text-slate-500">
                PostgreSQL stored preference: <span className="font-mono font-semibold">{authenticatedUser.preferredLanguage}</span>
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={saving}
            data-testid="save-language-pref-btn"
            className="inline-flex items-center justify-center rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-60"
          >
            {saving ? t('shell.languagePrefs.savingBtn') : t('shell.languagePrefs.saveBtn')}
          </button>
        </div>

        <p className="text-[11px] text-slate-500">{t('shell.languagePrefs.disclaimer')}</p>
      </form>
    </div>
  )
}
