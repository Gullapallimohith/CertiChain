import { useState } from 'react'
import { HelpCircle, ChevronDown, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'

export default function FaqPage() {
  const { t } = useTranslation('public')
  const [search, setSearch] = useState('')
  const [openIdx, setOpenIdx] = useState(0)

  const items = t('faq.items', { returnObjects: true }) || []
  const filtered = (Array.isArray(items) ? items : []).filter((item) => {
    const q = search.trim().toLowerCase()
    if (!q) return true
    return item.q.toLowerCase().includes(q) || item.a.toLowerCase().includes(q)
  })

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-12 sm:px-6 lg:px-8">
      <div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
          <HelpCircle className="h-3.5 w-3.5" />
          {t('faq.badge')}
        </span>
        <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900">{t('faq.title')}</h1>
        <p className="mt-1.5 text-sm text-slate-600">{t('faq.subtitle')}</p>
      </div>

      <div className="relative">
        <Search className="pointer-events-none absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder={t('faq.searchPlaceholder')}
          className="w-full rounded-2xl border border-slate-200 bg-white py-2.5 ps-10 pe-4 text-sm text-slate-900 shadow-xs focus:border-indigo-500 focus:outline-none"
        />
      </div>

      <div className="space-y-3">
        {filtered.map((item, idx) => {
          const isOpen = openIdx === idx
          return (
            <div
              key={idx}
              className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xs"
            >
              <button
                type="button"
                onClick={() => setOpenIdx(isOpen ? -1 : idx)}
                aria-expanded={isOpen}
                className="flex w-full items-center justify-between gap-4 px-5 py-4 text-start text-sm font-bold text-slate-900 hover:bg-slate-50"
              >
                <span>{item.q}</span>
                <ChevronDown
                  className={`h-4 w-4 shrink-0 text-slate-400 transition-transform ${
                    isOpen ? 'rotate-180' : ''
                  }`}
                />
              </button>
              {isOpen && (
                <div className="border-t border-slate-100 px-5 py-4 text-sm leading-relaxed text-slate-600">
                  {item.a}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
