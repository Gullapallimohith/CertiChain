import { useEffect, useMemo, useState } from 'react'
import { Building2, Search, Globe, CheckCircle2, MapPin, ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import { formatLocalizedDate, formatLocalizedNumber } from '../utils/formatIntl'
import { normalizeLanguageCode } from '../i18n/languages'

export default function InstitutionDirectoryPage() {
  const { t, i18n } = useTranslation(['public', 'common'])
  const lang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const [institutions, setInstitutions] = useState([])
  const [loading, setLoading] = useState(true)
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [error, setError] = useState('')

  useEffect(() => {
    setLoading(true)
    api
      .get('/institutions/approved/public')
      .then((res) => setInstitutions(Array.isArray(res.data) ? res.data : []))
      .catch((err) => setError(err.message || t('common:actions.noResults')))
      .finally(() => setLoading(false))
  }, [t])

  const institutionTypes = useMemo(
    () => [...new Set(institutions.map((i) => i.institution_type).filter(Boolean))],
    [institutions],
  )

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return institutions.filter((inst) => {
      if (typeFilter && inst.institution_type !== typeFilter) return false
      if (!q) return true
      return [inst.name, inst.institution_code, inst.city, inst.state, inst.country, inst.institution_type]
        .filter(Boolean)
        .some((val) => val.toLowerCase().includes(q))
    })
  }, [institutions, search, typeFilter])

  return (
    <div className="mx-auto max-w-6xl space-y-6 px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700">
            <ShieldCheck className="h-3.5 w-3.5" />
            {t('public:directory.badge')}
          </span>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            {t('public:directory.title')}
          </h1>
          <p className="mt-1.5 max-w-2xl text-sm text-slate-600">{t('public:directory.subtitle')}</p>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 shadow-xs">
          {t('public:directory.totalCount', { count: formatLocalizedNumber(filtered.length, lang) })}
        </div>
      </div>

      <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:flex-row">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-2.5 start-3 h-4 w-4 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder={t('public:directory.searchPlaceholder')}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 py-2 ps-9 pe-3 text-sm text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none"
          />
        </div>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none"
        >
          <option value="">{t('public:directory.filterTypeAll')}</option>
          {institutionTypes.map((tp) => (
            <option key={tp} value={tp}>
              {tp}
            </option>
          ))}
        </select>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((k) => (
            <div key={k} className="h-44 animate-pulse rounded-2xl border border-slate-200 bg-white" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <Building2 className="mx-auto h-10 w-10 text-slate-300" />
          <h2 className="mt-3 text-base font-bold text-slate-900">{t('public:directory.emptyTitle')}</h2>
          <p className="mt-1 text-xs text-slate-500">{t('public:directory.emptyDesc')}</p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {filtered.map((inst) => (
            <article
              key={inst.id}
              className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4"
            >
              <div className="space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                    <CheckCircle2 className="h-3 w-3" />
                    {t('public:directory.badgeApproved')}
                  </span>
                  <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-700">
                    {inst.institution_code}
                  </span>
                </div>
                <h2 className="text-base font-bold text-slate-900">{inst.name}</h2>
                <p className="text-xs font-medium text-indigo-700">{inst.institution_type}</p>
                {(inst.city || inst.country) && (
                  <p className="flex items-center gap-1.5 text-xs text-slate-500">
                    <MapPin className="h-3.5 w-3.5 shrink-0" />
                    <span>{[inst.city, inst.state, inst.country].filter(Boolean).join(', ')}</span>
                  </p>
                )}
              </div>

              <div className="border-t border-slate-100 pt-3 flex items-center justify-between gap-2 text-xs text-slate-500">
                <span>
                  {t('public:directory.registeredSince')}:{' '}
                  {formatLocalizedDate(inst.created_at, lang)}
                </span>
                {inst.official_domain && (
                  <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-700" data-ltr="true">
                    <Globe className="h-3 w-3 text-slate-400" />
                    {inst.official_domain}
                  </span>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
