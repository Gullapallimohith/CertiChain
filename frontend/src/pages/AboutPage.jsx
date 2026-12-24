import { Link } from 'react-router-dom'
import { ShieldCheck, Layers, FileCheck2, Globe, AlertCircle, ArrowRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'

export default function AboutPage() {
  const { t } = useTranslation(['public', 'common'])
  const pillars = t('public:about.pillars', { returnObjects: true }) || []
  const pillarIcons = [ShieldCheck, FileCheck2, Layers, Globe]

  return (
    <div className="mx-auto max-w-5xl space-y-10 px-4 py-12 sm:px-6 lg:px-8">
      <div className="rounded-3xl border border-slate-200 bg-white p-7 sm:p-10 shadow-xs space-y-4">
        <span className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
          {t('public:about.badge')}
        </span>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          {t('public:about.title')}
        </h1>
        <p className="text-base leading-relaxed text-slate-600">{t('public:about.subtitle')}</p>

        <div className="mt-6 rounded-2xl border border-slate-100 bg-slate-50 p-5">
          <h2 className="text-lg font-bold text-slate-900">{t('public:about.missionTitle')}</h2>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{t('public:about.missionBody')}</p>
        </div>
      </div>

      <section className="space-y-5">
        <h2 className="text-xl font-bold text-slate-900">{t('public:about.pillarsTitle')}</h2>
        <div className="grid gap-5 md:grid-cols-2">
          {Array.isArray(pillars) &&
            pillars.map((item, idx) => {
              const Icon = pillarIcons[idx % pillarIcons.length]
              return (
                <div
                  key={idx}
                  className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-2.5"
                >
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="text-base font-bold text-slate-900">{item.title}</h3>
                  <p className="text-sm leading-relaxed text-slate-600">{item.desc}</p>
                </div>
              )
            })}
        </div>
      </section>

      <div className="rounded-2xl border border-amber-200 bg-amber-50/80 p-6 flex flex-col gap-3 sm:flex-row sm:items-start">
        <AlertCircle className="h-5 w-5 shrink-0 text-amber-700 mt-0.5" />
        <div className="space-y-1">
          <h3 className="text-sm font-bold text-amber-950">{t('public:about.disclaimerTitle')}</h3>
          <p className="text-xs leading-relaxed text-amber-900">{t('public:about.disclaimerBody')}</p>
        </div>
      </div>

      <div className="flex flex-wrap gap-3">
        <Link
          to="/verify"
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          {t('common:nav.verify')}
          <ArrowRight className="h-4 w-4 rtl:rotate-180" />
        </Link>
        <Link
          to="/institutions"
          className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
        >
          {t('common:nav.institutions')}
        </Link>
      </div>
    </div>
  )
}
