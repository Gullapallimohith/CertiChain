import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Receipt,
  Search,
  ShieldCheck,
  ShieldAlert,
  AlertTriangle,
  Download,
  ExternalLink,
  ArrowLeft,
  Lock,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import StatusBadge from '../components/common/StatusBadge'
import { formatUtcTimestamp } from '../utils/verifyMapping'
import { SUPPORTED_LANGUAGES, getLanguageMeta, normalizeLanguageCode } from '../i18n/languages'

export default function ReceiptValidationPage() {
  const { t, i18n } = useTranslation(['verify', 'common'])
  const activeUiLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const { receiptCode: paramCode } = useParams()
  const navigate = useNavigate()
  const [inputCode, setInputCode] = useState(paramCode || '')
  const [receipt, setReceipt] = useState(null)
  const [loading, setLoading] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [receiptLang, setReceiptLang] = useState(activeUiLang)
  const [receiptMode, setReceiptMode] = useState(() => (activeUiLang === 'en' ? 'english' : 'bilingual'))

  useEffect(() => {
    setReceiptLang(activeUiLang)
    setReceiptMode(activeUiLang === 'en' ? 'english' : 'bilingual')
  }, [activeUiLang])

  const validateReceipt = useCallback(
    async (codeToLookup) => {
      const clean = (codeToLookup || '').trim()
      if (!clean) {
        setErrorMsg(t('verify:receiptValidation.placeholder'))
        return
      }
      setErrorMsg('')
      setLoading(true)
      try {
        const { data } = await api.get(`/verifications/public/receipts/${encodeURIComponent(clean)}`, {
          params: { lang: activeUiLang },
        })
        setReceipt(data)
      } catch (err) {
        setReceipt(null)
        setErrorMsg(err.message || t('verify:page.networkError'))
      } finally {
        setLoading(false)
      }
    },
    [activeUiLang, t],
  )

  useEffect(() => {
    if (paramCode) {
      setInputCode(paramCode)
      validateReceipt(paramCode)
    } else {
      setReceipt(null)
    }
  }, [paramCode, validateReceipt])

  const handleSubmit = (e) => {
    e.preventDefault()
    const clean = inputCode.trim()
    if (!clean) {
      setErrorMsg(t('verify:receiptValidation.placeholder'))
      return
    }
    if (clean !== paramCode) {
      navigate(`/receipts/${encodeURIComponent(clean)}`)
    } else {
      validateReceipt(clean)
    }
  }

  const handleDownloadPdf = async () => {
    if (!receipt?.receipt_code) return
    setDownloading(true)
    try {
      const effectiveMode = receiptLang === 'en' ? 'english' : receiptMode
      const pdfRes = await api.get(
        `/verifications/public/receipts/${encodeURIComponent(receipt.receipt_code)}/pdf`,
        {
          params: { lang: receiptLang, mode: effectiveMode },
          responseType: 'blob',
        },
      )
      const blobUrl = URL.createObjectURL(new Blob([pdfRes.data], { type: 'application/pdf' }))
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = `CertiChain_Receipt_${receipt.receipt_code}_${receiptLang}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000)
    } catch (err) {
      setErrorMsg(err.message || t('verify:page.networkError'))
    } finally {
      setDownloading(false)
    }
  }

  const receiptLangMeta = getLanguageMeta(receiptLang)

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link
            to="/verify"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 hover:text-indigo-800"
          >
            <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" />
            {t('common:nav.verify')}
          </Link>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            {t('verify:receiptValidation.title')}
          </h1>
          <p className="mt-1 text-sm text-slate-600">{t('verify:receiptValidation.subtitle')}</p>
        </div>
      </div>

      {/* Receipt Lookup Box */}
      <form
        onSubmit={handleSubmit}
        className="rounded-3xl border border-slate-200 bg-white p-5 sm:p-6 shadow-xs space-y-3"
      >
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
            <input
              id="receipt-id-input"
              type="text"
              value={inputCode}
              onChange={(e) => setInputCode(e.target.value)}
              placeholder={t('verify:receiptValidation.placeholder')}
              className="w-full rounded-xl border border-slate-300 py-2.5 pe-4 ps-10 font-mono text-sm outline-none focus:border-indigo-500"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {loading ? t('verify:receiptValidation.checking') : t('verify:receiptValidation.validateBtn')}
          </button>
        </div>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
            {errorMsg}
          </div>
        )}
      </form>

      {receipt && (
        <div className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm">
          {/* Authenticity Banner */}
          <div
            className={`border-b p-6 ${
              receipt.authenticity_valid
                ? 'border-emerald-200 bg-emerald-50/90 text-emerald-950'
                : 'border-rose-300 bg-rose-50/95 text-rose-950'
            }`}
          >
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex items-start gap-4">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl text-white ${
                    receipt.authenticity_valid ? 'bg-emerald-600' : 'bg-rose-600'
                  }`}
                >
                  {receipt.authenticity_valid ? (
                    <ShieldCheck className="h-7 w-7" />
                  ) : (
                    <ShieldAlert className="h-7 w-7" />
                  )}
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={receipt.integrity_status} />
                    <StatusBadge status={receipt.verification_method} />
                  </div>
                  <h2 className="mt-2 text-2xl font-extrabold tracking-tight">
                    {receipt.authenticity_valid
                      ? t('verify:receiptValidation.authenticTitle')
                      : t('verify:receiptValidation.tamperedTitle')}
                  </h2>
                  <p className="mt-1 text-sm">{receipt.authenticity_message}</p>
                </div>
              </div>

              <div className="text-xs sm:text-end">
                <p className="font-mono font-bold" data-ltr="true">{receipt.receipt_code}</p>
                <p className="mt-1 text-[11px] opacity-80">#{receipt.download_count}</p>
              </div>
            </div>
          </div>

          <div className="space-y-5 p-6">
            {receipt.status_changed_since_receipt && (
              <div
                role="status"
                className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950"
              >
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
                  <div>
                    <p className="font-bold">{t('verify:receiptValidation.statusChangedBanner')}</p>
                    <p className="mt-0.5">
                      <strong>{receipt.historical_label}</strong> &rarr;{' '}
                      <strong>{receipt.current_certificate_label}</strong>
                    </p>
                  </div>
                </div>
                {receipt.certificate_code && (
                  <Link
                    to={`/verify/${encodeURIComponent(receipt.certificate_code)}`}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-amber-800 px-3 py-1.5 font-semibold text-white hover:bg-amber-900 shrink-0"
                  >
                    {t('verify:page.verifyBtn')}
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                )}
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-slate-50/80 p-4 space-y-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  {t('verify:receiptValidation.historicalSection')}
                </p>
                <StatusBadge status={receipt.historical_status} />
                <p className="text-xs text-slate-700 font-mono" data-ltr="true">
                  {formatUtcTimestamp(receipt.verified_at)}
                </p>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-slate-50/80 p-4 space-y-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  {t('verify:receiptValidation.liveSection')}
                </p>
                {receipt.current_certificate_status ? (
                  <>
                    <StatusBadge status={receipt.current_certificate_status} />
                    <p className="text-xs text-slate-700 font-mono" data-ltr="true">
                      {formatUtcTimestamp(receipt.live_checked_at)}
                    </p>
                    <p className="text-xs text-slate-600">{receipt.current_certificate_message}</p>
                  </>
                ) : (
                  <p className="text-xs text-slate-500">—</p>
                )}
              </div>
            </div>

            <dl className="grid gap-4 rounded-2xl border border-slate-200 bg-slate-50/60 p-5 text-xs sm:grid-cols-2">
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">
                  {t('verify:result.fields.certificateId')}
                </dt>
                <dd className="mt-1 font-mono font-bold text-slate-900" data-ltr="true">
                  {receipt.certificate_code || '—'}
                </dd>
              </div>
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">
                  {t('verify:result.fields.maskedStudent')}
                </dt>
                <dd className="mt-1 font-semibold text-slate-900">{receipt.masked_student_name || '—'}</dd>
              </div>
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">
                  {t('verify:result.fields.institution')}
                </dt>
                <dd className="mt-1 font-semibold text-slate-900">{receipt.institution_name || '—'}</dd>
              </div>
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">
                  {t('verify:result.advanced.network')}
                </dt>
                <dd className="mt-1 font-semibold text-slate-900" data-ltr="true">
                  {receipt.network_name
                    ? `${receipt.network_name} (Chain ${receipt.chain_id || '—'}, #${receipt.block_number ?? '—'})`
                    : '—'}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-semibold uppercase tracking-wide text-slate-500">
                  {t('verify:result.advanced.txHash')}
                </dt>
                <dd className="mt-1 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                  {receipt.tx_hash || '—'}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-semibold uppercase tracking-wide text-slate-500">SHA-256</dt>
                <dd className="mt-1 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                  {receipt.snapshot_hash_sha256}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-semibold uppercase tracking-wide text-slate-500">HMAC-SHA256</dt>
                <dd className="mt-1 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                  {receipt.signature_hmac}
                </dd>
              </div>
            </dl>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap items-center gap-2.5">
                <select
                  aria-label={t('verify:result.receiptLanguageLabel')}
                  value={receiptLang}
                  onChange={(e) => {
                    const next = e.target.value
                    setReceiptLang(next)
                    if (next === 'en') setReceiptMode('english')
                    else if (receiptMode === 'english') setReceiptMode('bilingual')
                  }}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-800"
                >
                  {SUPPORTED_LANGUAGES.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.nativeName}
                    </option>
                  ))}
                </select>
                <select
                  aria-label={t('verify:result.receiptModeLabel')}
                  value={receiptLang === 'en' ? 'english' : receiptMode}
                  disabled={receiptLang === 'en'}
                  onChange={(e) => setReceiptMode(e.target.value)}
                  className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-800 disabled:opacity-60"
                >
                  <option value="bilingual">
                    {t('verify:result.modes.bilingual', { lang: receiptLangMeta.nativeName })}
                  </option>
                  <option value="selected">
                    {t('verify:result.modes.selected', { lang: receiptLangMeta.nativeName })}
                  </option>
                  <option value="english">{t('verify:result.modes.english')}</option>
                </select>
                <button
                  type="button"
                  onClick={handleDownloadPdf}
                  disabled={downloading}
                  className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
                >
                  <Download className="h-4 w-4" />
                  {downloading
                    ? t('verify:result.generatingReceipt')
                    : t('verify:receiptValidation.downloadPdfBtn')}
                </button>
                {receipt.certificate_code && (
                  <Link
                    to={`/verify/${encodeURIComponent(receipt.certificate_code)}`}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Receipt className="h-3.5 w-3.5" />
                    {t('verify:page.verifyBtn')}
                  </Link>
                )}
              </div>

              <p className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
                <Lock className="h-3.5 w-3.5" />
                <span>{t('verify:result.privacyFooter')}</span>
              </p>
            </div>

            {receipt.is_development_network && (
              <p className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2 text-[11px] text-amber-900">
                <strong>{t('verify:result.devNetworkTitle')}:</strong>{' '}
                {t('verify:result.devNetworkBody', { chainId: receipt.chain_id || 31337 })}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
