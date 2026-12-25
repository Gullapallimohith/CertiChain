import { CheckCircle2, XCircle, Clock, MinusCircle, Loader2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

const STEP_STYLE = {
  COMPLETED: {
    icon: CheckCircle2,
    badge: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-400/35',
    iconColor: 'text-emerald-600 dark:text-emerald-400',
  },
  FAILED: {
    icon: XCircle,
    badge: 'bg-rose-50 text-rose-700 ring-rose-600/20 dark:bg-rose-950/60 dark:text-rose-300 dark:ring-rose-400/35',
    iconColor: 'text-rose-600 dark:text-rose-400',
  },
  PENDING: {
    icon: Clock,
    badge: 'bg-amber-50 text-amber-800 ring-amber-600/25 dark:bg-amber-950/55 dark:text-amber-200 dark:ring-amber-400/35',
    iconColor: 'text-amber-600 dark:text-amber-400',
  },
  SKIPPED: {
    icon: MinusCircle,
    badge: 'bg-slate-100 text-slate-600 ring-slate-500/20 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-500/40',
    iconColor: 'text-slate-400 dark:text-slate-400',
  },
}

export default function VerificationProgressStepper({ loading, steps = [] }) {
  const { t } = useTranslation('verify')
  if (!loading && (!steps || steps.length === 0)) return null

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-xs font-bold uppercase tracking-wider text-slate-600">
          {t('stepper.title')}
        </h2>
        {loading && (
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-600">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            {t('page.verifyingBtn')}
          </span>
        )}
      </div>

      {loading ? (
        <div className="flex items-center gap-3 rounded-xl border border-indigo-100 bg-indigo-50/70 px-4 py-3 text-xs text-indigo-900 dark:border-indigo-500/30 dark:bg-indigo-950/50 dark:text-indigo-200">
          <Loader2 className="h-4 w-4 animate-spin text-indigo-600 dark:text-indigo-400 shrink-0" />
          <span>{t('page.verifyingBtn')}</span>
        </div>
      ) : (
        <ol className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
          {steps.map((step, idx) => {
            const cfg = STEP_STYLE[step.status] || STEP_STYLE.SKIPPED
            const Icon = cfg.icon
            const stepLabel = t(`stepper.steps.${step.key}`, { defaultValue: step.label })
            const tagLabel = t(`stepper.statusTags.${step.status}`, { defaultValue: step.status })
            return (
              <li
                key={step.key || idx}
                className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-3"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-1.5">
                    <Icon className={`h-4 w-4 shrink-0 ${cfg.iconColor}`} />
                    <span className="text-xs font-bold text-slate-800">
                      {idx + 1}. {stepLabel}
                    </span>
                  </div>
                </div>
                <p className="mt-1.5 text-[11px] leading-snug text-slate-600">{step.detail}</p>
                <span
                  className={`mt-2 self-start rounded-full px-2 py-0.5 text-[10px] font-semibold ring-1 ring-inset ${cfg.badge}`}
                >
                  {tagLabel}
                </span>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
