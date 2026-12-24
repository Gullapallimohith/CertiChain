import { Link } from 'react-router-dom'
import { Building2, ShieldCheck, Lock, Mail } from 'lucide-react'
import { useTranslation } from 'react-i18next'

export default function ContactPage() {
  const { t } = useTranslation(['public', 'common'])
  const cards = t('public:contact.cards', { returnObjects: true }) || []
  const icons = [Building2, ShieldCheck, Lock]

  return (
    <div className="mx-auto max-w-5xl space-y-8 px-4 py-12 sm:px-6 lg:px-8">
      <div className="space-y-3">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
          <Mail className="h-3.5 w-3.5" />
          {t('public:contact.badge')}
        </span>
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">{t('public:contact.title')}</h1>
        <p className="max-w-2xl text-sm text-slate-600">{t('public:contact.subtitle')}</p>
      </div>

      <div className="grid gap-5 md:grid-cols-3">
        {Array.isArray(cards) &&
          cards.map((card, idx) => {
            const Icon = icons[idx % icons.length]
            return (
              <div
                key={idx}
                className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3"
              >
                <div className="space-y-2.5">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h2 className="text-base font-bold text-slate-900">{card.title}</h2>
                  <p className="text-sm text-slate-600">{card.desc}</p>
                </div>
                <p className="rounded-xl bg-slate-50 p-3 text-xs text-slate-700">{card.detail}</p>
              </div>
            )
          })}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-5 text-xs text-slate-600">
        {t('public:contact.demoNote')}
      </div>

      <div className="flex flex-wrap gap-3">
        <Link
          to="/register-institution"
          className="rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
        >
          {t('common:nav.registerInstitution')}
        </Link>
        <Link
          to="/verify"
          className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          {t('common:nav.verify')}
        </Link>
      </div>
    </div>
  )
}
