import { FlaskConical } from 'lucide-react'
import { useTranslation } from 'react-i18next'

export default function PreviewModeBanner({ note }) {
  const { t } = useTranslation('common')
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-2.5 text-xs text-amber-900">
      <div className="flex items-center gap-2">
        <FlaskConical className="h-4 w-4 shrink-0 text-amber-700" />
        <span>
          <strong className="font-semibold">{t('preview.badge')}:</strong>{' '}
          {note || t('preview.notice')}
        </span>
      </div>
      <span className="rounded-md bg-amber-100 px-2 py-0.5 font-mono text-[11px] font-semibold text-amber-800">
        OFFLINE UI PREVIEW
      </span>
    </div>
  )
}
