import { useEffect, useState } from 'react'
import { CheckCircle2, Globe, Languages, AlertCircle, Sun, Moon, Monitor, Palette } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { SUPPORTED_LANGUAGES, getLanguageMeta, normalizeLanguageCode } from '../../i18n/languages'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import { formatLocalizedDateTime, formatLocalizedNumber } from '../../utils/formatIntl'

const THEME_MODES = [
  { id: 'light', Icon: Sun, labelKey: 'common:theme.light', descKey: 'dashboards:shell.appearancePrefs.lightDesc' },
  { id: 'dark', Icon: Moon, labelKey: 'common:theme.dark', descKey: 'dashboards:shell.appearancePrefs.darkDesc' },
  { id: 'system', Icon: Monitor, labelKey: 'common:theme.system', descKey: 'dashboards:shell.appearancePrefs.systemDesc' },
]

export default function LanguagePreferencesCard() {
  const { t, i18n } = useTranslation(['dashboards', 'common'])
  const { isAuthenticated, authenticatedUser, updatePreferredLanguage } = useAuth()
  const { themeMode, resolvedTheme, setThemeMode } = useTheme()
  const activeCode = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const [selected, setSelected] = useState(activeCode)
  const [saving, setSaving] = useState(false)
  const [savingTheme, setSavingTheme] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [themeFeedback, setThemeFeedback] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    setSelected(activeCode)
  }, [activeCode])

  const selectedMeta = getLanguageMeta(selected)

  const handleThemeSwitch = async (nextTheme) => {
    setSavingTheme(true)
    setThemeFeedback('')
    setError('')
    try {
      await setThemeMode(nextTheme)
      setThemeFeedback(
        isAuthenticated
          ? t('dashboards:shell.appearancePrefs.savedThemeDb')
          : t('dashboards:shell.appearancePrefs.savedThemeLocal'),
      )
    } catch (err) {
      setError(err?.message || t('dashboards:shell.appearancePrefs.errorThemeSaving'))
    } finally {
      setSavingTheme(false)
    }
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setFeedback('')
    setError('')
    try {
      await updatePreferredLanguage(selected)
      setFeedback(
        isAuthenticated ? t('dashboards:shell.languagePrefs.savedDb') : t('dashboards:shell.languagePrefs.savedLocal'),
      )
    } catch (err) {
      setError(err?.message || t('dashboards:shell.languagePrefs.errorSaving'))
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
        isAuthenticated ? t('dashboards:shell.languagePrefs.savedDb') : t('dashboards:shell.languagePrefs.savedLocal'),
      )
    } catch (err) {
      setError(err?.message || t('dashboards:shell.languagePrefs.errorSaving'))
    }
  }

  return (
    <div
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs dark:border-slate-700/80 dark:bg-[#162033] space-y-6"
      data-testid="language-preferences-card"
    >
      {/* Appearance & Theme Section */}
      <div className="space-y-4 border-b border-slate-200 pb-6 dark:border-slate-700/80" data-testid="appearance-preferences-card">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
              <Palette className="h-5 w-5" />
            </div>
            <div>
              <h2 className="cc-card-title text-base font-bold text-slate-900 dark:text-slate-100">
                {t('dashboards:shell.appearancePrefs.title')}
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                {t('dashboards:shell.appearancePrefs.subtitle')}
              </p>
            </div>
          </div>

          <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-200">
            {resolvedTheme === 'dark' ? (
              <Moon className="h-3.5 w-3.5 text-indigo-500 dark:text-indigo-400" />
            ) : (
              <Sun className="h-3.5 w-3.5 text-amber-500 dark:text-amber-400" />
            )}
            <span>
              {t(`common:theme.${themeMode}`)}
              {themeMode === 'system'
                ? ` (${resolvedTheme === 'dark' ? t('common:theme.dark') : t('common:theme.light')})`
                : ''}
            </span>
          </span>
        </div>

        {themeFeedback && (
          <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400" />
            <span>{themeFeedback}</span>
          </div>
        )}

        <div className="grid gap-3 sm:grid-cols-3">
          {THEME_MODES.map((opt) => {
            const Icon = opt.Icon
            const active = themeMode === opt.id
            return (
              <button
                key={opt.id}
                type="button"
                disabled={savingTheme}
                onClick={() => handleThemeSwitch(opt.id)}
                data-testid={`pref-theme-${opt.id}`}
                className={`rounded-xl border px-4 py-3 text-start transition ${
                  active
                    ? 'border-indigo-600 bg-indigo-50/90 text-indigo-950 shadow-xs ring-1 ring-indigo-600 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-100 dark:ring-indigo-400'
                    : 'border-slate-200 bg-slate-50/70 text-slate-700 hover:border-indigo-300 hover:bg-white dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-200 dark:hover:border-indigo-500/50 dark:hover:bg-slate-800'
                }`}
              >
                <div className="flex items-center gap-2">
                  <Icon className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
                  <span className="text-sm font-bold">{t(opt.labelKey)}</span>
                </div>
                <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">{t(opt.descKey)}</p>
              </button>
            )
          })}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 dark:text-slate-400">
          <span>{t('dashboards:shell.appearancePrefs.themeSubtitle')}</span>
          {authenticatedUser?.preferredTheme && (
            <span>
              {t('dashboards:shell.appearancePrefs.storedThemeLabel')}:{' '}
              <span className="font-mono font-semibold text-slate-700 dark:text-slate-200" data-testid="stored-theme-db">
                {authenticatedUser.preferredTheme}
              </span>
            </span>
          )}
        </div>
      </div>

      {/* Language & Regional Section */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
            <Languages className="h-5 w-5" />
          </div>
          <div>
            <h2 className="cc-card-title text-base font-bold text-slate-900 dark:text-slate-100">
              {t('dashboards:shell.languagePrefs.title')}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">{t('dashboards:shell.languagePrefs.subtitle')}</p>
          </div>
        </div>

        <span className="inline-flex items-center gap-1.5 rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-700 dark:bg-slate-800 dark:text-slate-200">
          <Globe className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
          {t('dashboards:shell.languagePrefs.directionLabel')}:{' '}
          <span className="font-mono uppercase">
            {selectedMeta.dir === 'rtl' ? t('dashboards:shell.languagePrefs.rtlValue') : t('dashboards:shell.languagePrefs.ltrValue')}
          </span>
        </span>
      </div>

      {feedback && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400" />
          <span>{feedback}</span>
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-900 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
          <AlertCircle className="h-4 w-4 shrink-0 text-rose-700 dark:text-rose-400" />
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
                    ? 'border-indigo-600 bg-indigo-50/90 text-indigo-950 shadow-xs ring-1 ring-indigo-600 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-100 dark:ring-indigo-400'
                    : 'border-slate-200 bg-slate-50/60 text-slate-700 hover:border-indigo-200 hover:bg-white dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-200 dark:hover:border-indigo-500/50 dark:hover:bg-slate-800'
                }`}
              >
                <div className="text-sm font-bold leading-tight">{lang.nativeName}</div>
                <div className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                  {lang.name} • {lang.dir.toUpperCase()}
                </div>
              </button>
            )
          })}
        </div>

        <div className="flex flex-col gap-3 rounded-xl border border-slate-100 bg-slate-50 p-4 dark:border-slate-700/80 dark:bg-slate-800/60 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1 text-xs">
            <p className="font-semibold text-slate-700 dark:text-slate-200">{t('dashboards:shell.languagePrefs.samplePreview')}</p>
            <p className="text-slate-600 dark:text-slate-300" data-testid="intl-sample-preview">
              {formatLocalizedDateTime(new Date('2026-12-24T10:30:00Z'), selected, { utc: true })} •{' '}
              {formatLocalizedNumber(12485, selected)}
            </p>
            {authenticatedUser?.preferredLanguage && (
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                PostgreSQL stored preference: <span className="font-mono font-semibold">{authenticatedUser.preferredLanguage}</span>
              </p>
            )}
          </div>

          <button
            type="submit"
            disabled={saving}
            data-testid="save-language-pref-btn"
            className="inline-flex items-center justify-center rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 dark:bg-indigo-500 dark:hover:bg-indigo-400 disabled:opacity-60"
          >
            {saving ? t('dashboards:shell.languagePrefs.savingBtn') : t('dashboards:shell.languagePrefs.saveBtn')}
          </button>
        </div>

        <p className="text-[11px] text-slate-500 dark:text-slate-400">{t('dashboards:shell.languagePrefs.disclaimer')}</p>
      </form>
    </div>
  )
}
