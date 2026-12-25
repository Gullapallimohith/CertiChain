import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ShieldCheck,
  ShieldAlert,
  Ban,
  Clock,
  HelpCircle,
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Download,
  ExternalLink,
  Upload,
  RotateCcw,
  Lock,
  Receipt,
  CheckCircle2,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import StatusBadge from '../common/StatusBadge'
import { formatUtcTimestamp } from '../../utils/verifyMapping'
import { SUPPORTED_LANGUAGES, getLanguageMeta, normalizeLanguageCode } from '../../i18n/languages'
import { formatLocalizedDate, formatLocalizedDateTime } from '../../utils/formatIntl'

const STATUS_STYLE = {
  DOCUMENT_INTEGRITY_VERIFIED: {
    toneClass: 'border-emerald-300 bg-emerald-50/90 text-emerald-950 dark:border-emerald-500/45 dark:bg-emerald-950/45 dark:text-emerald-100',
    iconBgClass: 'bg-emerald-600 text-white dark:bg-emerald-500',
    pillClass: 'bg-emerald-100 text-emerald-900 border-emerald-300 dark:bg-emerald-950/80 dark:text-emerald-200 dark:border-emerald-500/40',
    Icon: ShieldCheck,
  },
  BLOCKCHAIN_REGISTRATION_CONFIRMED: {
    toneClass: 'border-emerald-300 bg-emerald-50/75 text-emerald-950 dark:border-emerald-500/40 dark:bg-emerald-950/35 dark:text-emerald-100',
    iconBgClass: 'bg-emerald-600 text-white dark:bg-emerald-500',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-950/70 dark:text-amber-200 dark:border-amber-500/40',
    Icon: ShieldCheck,
  },
  DOCUMENT_HASH_MISMATCH: {
    toneClass: 'border-rose-300 bg-rose-50/95 text-rose-950 dark:border-rose-500/45 dark:bg-rose-950/45 dark:text-rose-100',
    iconBgClass: 'bg-rose-600 text-white dark:bg-rose-500',
    pillClass: 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-950/80 dark:text-rose-200 dark:border-rose-500/40',
    Icon: ShieldAlert,
  },
  CERTIFICATE_REVOKED: {
    toneClass: 'border-red-300 bg-red-50/95 text-red-950 dark:border-red-500/45 dark:bg-red-950/45 dark:text-red-100',
    iconBgClass: 'bg-red-600 text-white dark:bg-red-500',
    pillClass: 'bg-red-100 text-red-900 border-red-300 dark:bg-red-950/80 dark:text-red-200 dark:border-red-500/40',
    Icon: Ban,
  },
  BLOCKCHAIN_REGISTRATION_PENDING: {
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950 dark:border-amber-500/45 dark:bg-amber-950/40 dark:text-amber-100',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-950/80 dark:text-amber-200 dark:border-amber-500/40',
    Icon: Clock,
  },
  PENDING_BLOCKCHAIN_REGISTRATION: {
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950 dark:border-amber-500/45 dark:bg-amber-950/40 dark:text-amber-100',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-950/80 dark:text-amber-200 dark:border-amber-500/40',
    Icon: Clock,
  },
  INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN: {
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950 dark:border-amber-500/45 dark:bg-amber-950/40 dark:text-amber-100',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-sky-100 text-sky-900 border-sky-300 dark:bg-sky-950/80 dark:text-sky-200 dark:border-sky-500/40',
    Icon: Clock,
  },
  LEGACY_VERIFICATION_PENDING: {
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950 dark:border-amber-500/45 dark:bg-amber-950/40 dark:text-amber-100',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-950/80 dark:text-amber-200 dark:border-amber-500/40',
    Icon: Clock,
  },
  CERTIFICATE_NOT_FOUND: {
    toneClass: 'border-slate-300 bg-slate-50 text-slate-900 dark:border-slate-600 dark:bg-slate-800/80 dark:text-slate-100',
    iconBgClass: 'bg-slate-600 text-white dark:bg-slate-500',
    pillClass: 'bg-slate-200 text-slate-800 border-slate-300 dark:bg-slate-700 dark:text-slate-200 dark:border-slate-600',
    Icon: HelpCircle,
  },
  BLOCKCHAIN_TEMPORARILY_UNAVAILABLE: {
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950 dark:border-amber-500/45 dark:bg-amber-950/40 dark:text-amber-100',
    iconBgClass: 'bg-amber-600 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300 dark:bg-amber-950/80 dark:text-amber-200 dark:border-amber-500/40',
    Icon: AlertTriangle,
  },
  VERIFICATION_REQUIRES_RECONCILIATION: {
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950 dark:border-amber-500/45 dark:bg-amber-950/40 dark:text-amber-100',
    iconBgClass: 'bg-amber-600 text-white',
    pillClass: 'bg-orange-100 text-orange-900 border-orange-300 dark:bg-orange-950/80 dark:text-orange-200 dark:border-orange-500/40',
    Icon: AlertTriangle,
  },
  LEGACY_VERIFICATION_REJECTED: {
    toneClass: 'border-rose-300 bg-rose-50/95 text-rose-950 dark:border-rose-500/45 dark:bg-rose-950/45 dark:text-rose-100',
    iconBgClass: 'bg-rose-600 text-white dark:bg-rose-500',
    pillClass: 'bg-rose-100 text-rose-900 border-rose-300 dark:bg-rose-950/80 dark:text-rose-200 dark:border-rose-500/40',
    Icon: ShieldAlert,
  },
}

export default function VerificationResultCard({
  result,
  onSwitchToPdfUpload,
  onReset,
  onReceiptGenerated,
}) {
  const { t, i18n } = useTranslation(['verify', 'common'])
  const activeUiLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [receiptLoading, setReceiptLoading] = useState(false)
  const [receiptError, setReceiptError] = useState('')
  const [issuedReceipt, setIssuedReceipt] = useState(null)
  const [receiptLang, setReceiptLang] = useState(activeUiLang)
  const [receiptMode, setReceiptMode] = useState(() => (activeUiLang === 'en' ? 'english' : 'bilingual'))

  useEffect(() => {
    setReceiptLang(activeUiLang)
    setReceiptMode(activeUiLang === 'en' ? 'english' : 'bilingual')
  }, [activeUiLang])

  useEffect(() => {
    setIssuedReceipt(null)
    setReceiptError('')
    setShowAdvanced(false)
  }, [result?.certificateCode, result?.verifiedAt, result?.verificationStatus])

  if (!result) return null

  const codeKey = result?.verificationStatus || 'UNKNOWN'
  const styleCfg = STATUS_STYLE[codeKey] || {
    toneClass: 'border-slate-300 bg-slate-50 text-slate-900',
    iconBgClass: 'bg-slate-600 text-white',
    pillClass: 'bg-slate-200 text-slate-800 border-slate-300',
    Icon: HelpCircle,
  }
  const heading = t(`verify:result.statuses.${codeKey}.heading`, {
    defaultValue: result?.verificationLabel || 'VERIFICATION STATUS',
  })
  const badgeLabel = t(`verify:result.statuses.${codeKey}.badge`, {
    defaultValue: codeKey,
  })
  const explanation = t(`verify:result.statuses.${codeKey}.explanation`, {
    defaultValue: result?.message || '',
  })
  const BannerIcon = styleCfg.Icon
  const receiptLangMeta = getLanguageMeta(receiptLang)

  const handleDownloadReceipt = async () => {
    setReceiptLoading(true)
    setReceiptError('')
    try {
      let receipt = issuedReceipt
      if (!receipt) {
        const { data } = await api.post('/verifications/public/receipts', {
          certificate_code: result.certificateCode || undefined,
          verification_method: result.verificationMethod || 'ID_LOOKUP',
          attestation_token: result.receiptAttestationToken || undefined,
        })
        receipt = data
        setIssuedReceipt(receipt)
        onReceiptGenerated?.(receipt)
      }

      const effectiveMode = receiptLang === 'en' ? 'english' : receiptMode
      const pdfRes = await api.get(`/verifications/public/receipts/${encodeURIComponent(receipt.receipt_code)}/pdf`, {
        params: { lang: receiptLang, mode: effectiveMode },
        responseType: 'blob',
      })
      const blobUrl = URL.createObjectURL(new Blob([pdfRes.data], { type: 'application/pdf' }))
      const anchor = document.createElement('a')
      anchor.href = blobUrl
      anchor.download = `CertiChain_Receipt_${receipt.receipt_code}_${receiptLang}.pdf`
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000)
    } catch (err) {
      setReceiptError(err.message || t('verify:page.networkError'))
    } finally {
      setReceiptLoading(false)
    }
  }

  return (
    <section
      id="verification-result"
      aria-label={t('verify:result.summarySection')}
      data-testid="verification-result-card"
      className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm"
    >
      {/* Prominent Result Banner */}
      <div className={`border-b p-6 sm:p-7 ${styleCfg.toneClass}`}>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-4">
            <div className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl shadow-xs ${styleCfg.iconBgClass}`}>
              <BannerIcon className="h-8 w-8" aria-hidden="true" />
            </div>
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider ${styleCfg.pillClass}`}>
                  {badgeLabel}
                </span>
                {result.credentialOrigin && (
                  <StatusBadge
                    status={
                      String(result.credentialOrigin).startsWith('LEGACY')
                        ? 'LEGACY_INSTITUTION_VERIFIED'
                        : 'BLOCKCHAIN_ISSUED'
                    }
                  />
                )}
                {result.verificationMethod && <StatusBadge status={result.verificationMethod} />}
              </div>
              <h2 className="cc-section-title font-extrabold" data-testid="verification-status-heading">
                {heading}
              </h2>
              <p className="text-sm font-medium opacity-95" data-testid="verification-status-explanation">
                {explanation}
              </p>
            </div>
          </div>

          <div className="shrink-0 text-start sm:text-end text-xs opacity-85">
            <p className="font-semibold uppercase tracking-wide text-[10px]">
              {t('verify:result.fields.verifiedAt')}
            </p>
            <p className="mt-0.5 font-mono font-semibold" data-ltr="true">
              {formatUtcTimestamp(result.verifiedAt)}
            </p>
            <p className="mt-0.5 text-[11px]">
              {formatLocalizedDateTime(result.verifiedAt, activeUiLang, { utc: true })}
            </p>
          </div>
        </div>
      </div>

      {/* Main Details */}
      <div className="space-y-5 p-6 sm:p-7">
        {result.isRevoked && (
          <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-xs text-red-900 dark:border-red-500/40 dark:bg-red-950/45 dark:text-red-100 space-y-1">
            <p className="font-bold">{t('verify:result.fields.revocationDate')}</p>
            <p>
              <span className="font-mono font-semibold" data-ltr="true">{formatUtcTimestamp(result.revokedAt)}</span>
              {result.revocationReasonCategory ? ` • ${result.revocationReasonCategory}` : ''}
            </p>
            {result.revocationTxHash && (
              <p className="break-all font-mono text-[11px]" data-ltr="true">{result.revocationTxHash}</p>
            )}
          </div>
        )}

        {result.isSuperseded && result.supersededByCode && (
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-950 dark:border-orange-500/40 dark:bg-orange-950/45 dark:text-orange-100">
            <div>
              <p className="font-bold">{t('verify:result.fields.supersededNote')}</p>
              <p className="mt-0.5">
                <code className="font-mono font-bold">{result.supersededByCode}</code>
              </p>
            </div>
            <Link
              to={`/verify/${encodeURIComponent(result.supersededByCode)}`}
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-700 px-3 py-1.5 font-semibold text-white hover:bg-orange-800 shrink-0"
            >
              {t('verify:page.verifyBtn')}
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </div>
        )}

        {result.verificationStatus === 'BLOCKCHAIN_REGISTRATION_CONFIRMED' && !result.pdfChecked && onSwitchToPdfUpload && (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 text-xs text-indigo-950 dark:border-indigo-500/40 dark:bg-indigo-950/50 dark:text-indigo-100">
            <div>
              <p className="font-bold">{t('verify:result.qrOnlyWarningTitle')}</p>
              <p className="mt-0.5 text-indigo-900/90 dark:text-indigo-200">{t('verify:result.qrOnlyWarningBody')}</p>
            </div>
            <button
              type="button"
              onClick={onSwitchToPdfUpload}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-700 shrink-0"
            >
              <Upload className="h-3.5 w-3.5" />
              {t('verify:result.uploadPdfAction')}
            </button>
          </div>
        )}

        {/* Core Credential & Status Grid (Original academic strings remain strictly unmodified) */}
        <dl className="grid gap-4 rounded-2xl border border-slate-200 bg-slate-50/70 p-5 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.certificateId')}
            </dt>
            <dd className="mt-1 font-mono text-xs font-bold text-slate-900 break-all" data-ltr="true">
              {result.certificateCode || '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.origin')}
            </dt>
            <dd className="mt-1 font-semibold text-slate-800">
              {String(result.credentialOrigin || '').startsWith('LEGACY')
                ? t('verify:result.originLegacy')
                : t('verify:result.originNative')}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.certificateType')}
            </dt>
            <dd className="mt-1 font-semibold text-slate-800">{result.certificateType || '—'}</dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.maskedStudent')}
            </dt>
            <dd className="mt-1 font-semibold text-slate-900" data-testid="result-masked-student">
              {result.maskedStudentName || '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.institution')}
            </dt>
            <dd className="mt-1 flex flex-wrap items-center gap-2 font-semibold text-slate-900" data-testid="result-institution-name">
              <span>{result.institutionName || '—'}</span>
              {result.institutionStatus && <StatusBadge status={result.institutionStatus} />}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.degreeCourse')}
            </dt>
            <dd className="mt-1 font-semibold text-slate-800">
              {result.degreeOrCourse || result.certificateTitle || '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.issueDate')}
            </dt>
            <dd className="mt-1 font-semibold text-slate-800">
              {result.issueDate ? formatLocalizedDate(result.issueDate, activeUiLang) : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.instStatus')}
            </dt>
            <dd className="mt-1">
              <StatusBadge status={result.institutionalVerificationStatus || 'UNKNOWN'} />
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.chainStatus')}
            </dt>
            <dd className="mt-1">
              <StatusBadge status={result.blockchainRegistrationStatus || (result.onChainAnchored ? 'CONFIRMED' : 'NOT_REGISTERED')} />
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.fields.docStatus')}
            </dt>
            <dd className="mt-1">
              <StatusBadge status={result.documentIntegrityStatus || (result.pdfChecked ? 'VERIFIED' : 'NOT_CHECKED')} />
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.advanced.network')}
            </dt>
            <dd className="mt-1 font-semibold text-slate-800" data-ltr="true">
              {result.networkName ? `${result.networkName} (Chain ${result.chainId || '—'})` : '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {t('verify:result.advanced.blockNumber')}
            </dt>
            <dd className="mt-1 font-mono text-xs font-semibold text-slate-800" data-ltr="true">
              {result.blockNumber ?? '—'}
            </dd>
          </div>
        </dl>

        {/* Collapsible Advanced Blockchain & Cryptographic Metadata */}
        <div className="rounded-2xl border border-slate-200 bg-white">
          <button
            type="button"
            aria-expanded={showAdvanced}
            onClick={() => setShowAdvanced((v) => !v)}
            className="flex w-full items-center justify-between px-4 py-3 text-start text-xs font-bold text-slate-700 hover:bg-slate-50"
          >
            <span>
              {showAdvanced ? t('verify:result.advancedToggleHide') : t('verify:result.advancedToggleShow')}
            </span>
            {showAdvanced ? <ChevronUp className="h-4 w-4 text-slate-500" /> : <ChevronDown className="h-4 w-4 text-slate-500" />}
          </button>

          {showAdvanced && (
            <div className="border-t border-slate-100 px-4 py-4 space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="font-semibold text-slate-500">{t('verify:result.advanced.txHash')}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                    {result.txHash || '—'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">{t('verify:result.advanced.contract')}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                    {result.contractAddress || '—'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">{t('verify:result.advanced.regHash')}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                    {result.registeredHashSha256 || '—'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">{t('verify:result.advanced.upHash')}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all" data-ltr="true">
                    {result.uploadedPdfSha256 || '—'}
                  </p>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Receipt Confirmation / Errors */}
        {receiptError && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
            {receiptError}
          </div>
        )}

        {issuedReceipt && (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950 dark:border-emerald-500/40 dark:bg-emerald-950/45 dark:text-emerald-100">
            <div className="flex items-start gap-2.5">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700 dark:text-emerald-400" />
              <div>
                <p className="font-bold">
                  {t('verify:result.receiptIssued', { code: issuedReceipt.receipt_code })}
                </p>
              </div>
            </div>
            <Link
              to={`/receipts/${encodeURIComponent(issuedReceipt.receipt_code)}`}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-emerald-300 bg-white px-3 py-1.5 font-semibold text-emerald-800 hover:bg-emerald-50 dark:border-emerald-500/40 dark:bg-slate-800 dark:text-emerald-300 dark:hover:bg-slate-700 shrink-0"
            >
              <Receipt className="h-3.5 w-3.5" />
              {t('verify:result.validateReceiptLink')}
            </Link>
          </div>
        )}

        {/* Multilingual Receipt Generation & Actions */}
        <div className="rounded-2xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-700/80 dark:bg-slate-800/50 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-bold text-slate-800">{t('verify:result.receiptBoxTitle')}</p>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label={t('verify:result.receiptLanguageLabel')}
                data-testid="receipt-lang-select"
                value={receiptLang}
                onChange={(e) => {
                  const next = e.target.value
                  setReceiptLang(next)
                  if (next === 'en') setReceiptMode('english')
                  else if (receiptMode === 'english') setReceiptMode('bilingual')
                }}
                className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800"
              >
                {SUPPORTED_LANGUAGES.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.nativeName} ({l.code.toUpperCase()})
                  </option>
                ))}
              </select>

              <select
                aria-label={t('verify:result.receiptModeLabel')}
                data-testid="receipt-mode-select"
                value={receiptLang === 'en' ? 'english' : receiptMode}
                disabled={receiptLang === 'en'}
                onChange={(e) => setReceiptMode(e.target.value)}
                className="rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-800 disabled:opacity-60"
              >
                <option value="bilingual">
                  {t('verify:result.modes.bilingual', { lang: receiptLangMeta.nativeName })}
                </option>
                <option value="selected">
                  {t('verify:result.modes.selected', { lang: receiptLangMeta.nativeName })}
                </option>
                <option value="english">{t('verify:result.modes.english')}</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <button
                type="button"
                onClick={handleDownloadReceipt}
                disabled={receiptLoading}
                data-testid="download-receipt-btn"
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500 disabled:opacity-60"
              >
                <Download className="h-4 w-4" />
                {receiptLoading ? t('verify:result.generatingReceipt') : t('verify:result.downloadReceiptBtn')}
              </button>

              {onReset && (
                <button
                  type="button"
                  onClick={onReset}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <RotateCcw className="h-3.5 w-3.5" />
                  {t('verify:result.verifyAnother')}
                </button>
              )}
            </div>

            <p className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
              <Lock className="h-3.5 w-3.5 shrink-0 text-slate-400" />
              <span>{t('verify:result.privacyFooter')}</span>
            </p>
          </div>
        </div>

        {result.isDevelopmentNetwork && (
          <p className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2 text-[11px] text-amber-900 dark:border-amber-500/35 dark:bg-amber-950/45 dark:text-amber-200">
            <strong>{t('verify:result.devNetworkTitle')}:</strong>{' '}
            {t('verify:result.devNetworkBody', { chainId: result.chainId || 31337 })}
          </p>
        )}
      </div>
    </section>
  )
}
