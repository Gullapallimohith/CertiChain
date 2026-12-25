import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Search, Upload, QrCode, ShieldCheck, FileText, ImagePlus, Activity, Receipt } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import VerificationResultCard from '../components/verification/VerificationResultCard'
import VerificationProgressStepper from '../components/verification/VerificationProgressStepper'
import QrScannerPanel, { QrImageUploadBox } from '../components/verification/QrScannerPanel'
import StatusBadge from '../components/common/StatusBadge'
import { normalizeVerifyPayload } from '../utils/verifyMapping'
import { normalizeLanguageCode } from '../i18n/languages'

const VERIFICATION_TAB_META = [
  { id: 'id', labelKey: 'page.tabs.id', icon: Search },
  { id: 'camera', labelKey: 'page.tabs.camera', icon: QrCode },
  { id: 'pdf', labelKey: 'page.tabs.pdf', icon: Upload },
  { id: 'qr-image', labelKey: 'page.tabs.qrImage', icon: ImagePlus },
]

export default function PublicVerifyPage() {
  const { t, i18n } = useTranslation(['verify', 'common'])
  const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const { certificateCode: paramCode } = useParams()
  const navigate = useNavigate()
  const [activeMode, setActiveMode] = useState('id')
  const [queryCode, setQueryCode] = useState(paramCode || '')
  const [pdfCertCode, setPdfCertCode] = useState(paramCode || '')
  const [uploadedFile, setUploadedFile] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [chainHealth, setChainHealth] = useState(null)

  useEffect(() => {
    api
      .get('/blockchain/health')
      .then((res) => setChainHealth(res.data))
      .catch(() => setChainHealth(null))
  }, [])

  const runLiveLookup = useCallback(
    async (codeToCheck, method = 'ID_LOOKUP') => {
      setErrorMsg('')
      const normalized = (codeToCheck || '').trim()
      if (!normalized) {
        setErrorMsg(t('verify:page.missingIdError'))
        return
      }

      setLoading(true)
      try {
        const { data } = await api.get(`/verifications/public/${encodeURIComponent(normalized)}`, {
          params: { method, lang: activeLang },
        })
        setResult(normalizeVerifyPayload(data))
        setPdfCertCode(normalized)
      } catch (err) {
        setErrorMsg(err.message || t('verify:page.networkError'))
      } finally {
        setLoading(false)
      }
    },
    [activeLang, t],
  )

  useEffect(() => {
    if (paramCode) {
      setQueryCode(paramCode)
      setPdfCertCode(paramCode)
      runLiveLookup(paramCode, 'QR_URL')
    }
  }, [paramCode, runLiveLookup])

  const handleQrResolved = useCallback(
    (parsed, method) => {
      setErrorMsg('')
      if (!parsed?.valid || !parsed.code) return
      if (parsed.kind === 'receipt') {
        navigate(`/receipts/${encodeURIComponent(parsed.code)}`)
        return
      }
      setQueryCode(parsed.code)
      setPdfCertCode(parsed.code)
      runLiveLookup(parsed.code, method || 'QR_SCAN')
    },
    [navigate, runLiveLookup],
  )

  const handlePdfVerify = async (e) => {
    e.preventDefault()
    if (!uploadedFile) {
      setErrorMsg(t('verify:page.missingPdfError'))
      return
    }
    setErrorMsg('')
    setLoading(true)
    try {
      const formData = new FormData()
      formData.append('file', uploadedFile)
      formData.append('lang', activeLang)
      if (pdfCertCode.trim()) {
        formData.append('certificate_code', pdfCertCode.trim())
      }
      const { data } = await api.post('/verifications/public/verify-pdf', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setResult(normalizeVerifyPayload(data))
    } catch (err) {
      setErrorMsg(err.message || t('verify:page.networkError'))
    } finally {
      setLoading(false)
    }
  }

  const handleReset = () => {
    setResult(null)
    setErrorMsg('')
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:border dark:border-indigo-500/35 dark:bg-indigo-950/50 dark:text-indigo-300">
            <ShieldCheck className="h-4 w-4 shrink-0" />
            <span>{t('verify:page.badge')}</span>
          </div>
          <h1 className="cc-page-title mt-3 font-bold text-slate-900 dark:text-slate-50">
            {t('verify:page.title')}
          </h1>
          <p className="cc-body-text mt-1.5 text-sm text-slate-600 dark:text-slate-300">{t('verify:page.subtitle')}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Link
            to="/receipts"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <Receipt className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            {t('verify:page.validateReceiptBtn')}
          </Link>

          {chainHealth && (
            <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs shadow-xs dark:border-slate-700 dark:bg-[#162033]">
              <Activity className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
              <div>
                <p className="font-semibold text-slate-700 dark:text-slate-200" data-ltr="true">
                  Chain {chainHealth.expected_chain_id} ({chainHealth.network_name})
                </p>
                <StatusBadge status={chainHealth.status_label} className="mt-0.5" />
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 4 Verification Methods */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 sm:p-6 shadow-xs dark:border-slate-700/80 dark:bg-[#162033] space-y-5">
        <div
          role="tablist"
          aria-label={t('verify:page.title')}
          className="grid grid-cols-2 gap-2 border-b border-slate-100 pb-4 dark:border-slate-700/80 sm:grid-cols-4"
        >
          {VERIFICATION_TAB_META.map((tab) => {
            const Icon = tab.icon
            const selected = activeMode === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => {
                  setErrorMsg('')
                  setActiveMode(tab.id)
                }}
                className={`cc-btn-text inline-flex items-center justify-center gap-1.5 rounded-xl px-2.5 py-2.5 text-[11px] sm:px-3 sm:text-xs font-semibold transition text-center leading-tight ${
                  selected
                    ? 'bg-indigo-600 text-white shadow-xs dark:bg-indigo-500'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{t(`verify:${tab.labelKey}`)}</span>
              </button>
            )
          })}
        </div>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
            {errorMsg}
          </div>
        )}

        {activeMode === 'id' && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              runLiveLookup(queryCode, 'ID_LOOKUP')
            }}
            className="space-y-3"
          >
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  aria-label="Certificate ID"
                  value={queryCode}
                  onChange={(e) => setQueryCode(e.target.value)}
                  placeholder={t('verify:page.idPlaceholder')}
                  className="w-full rounded-xl border border-slate-300 py-2.5 pe-4 ps-10 font-mono text-sm outline-none focus:border-indigo-500"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {loading ? t('verify:page.verifyingBtn') : t('verify:page.verifyBtn')}
              </button>
            </div>
            <p className="text-[11px] text-slate-500">{t('verify:page.idHint')}</p>
          </form>
        )}

        {activeMode === 'camera' && (
          <QrScannerPanel
            active={activeMode === 'camera'}
            onQrResolved={handleQrResolved}
            onFallbackToId={() => setActiveMode('id')}
            onFallbackToImage={() => setActiveMode('qr-image')}
          />
        )}

        {activeMode === 'pdf' && (
          <form onSubmit={handlePdfVerify} className="space-y-4">
            <div>
              <label htmlFor="public-pdf-cert-code" className="block text-xs font-semibold text-slate-700">
                {t('verify:page.pdfCodeOptional')}
              </label>
              <input
                id="public-pdf-cert-code"
                type="text"
                value={pdfCertCode}
                onChange={(e) => setPdfCertCode(e.target.value)}
                placeholder="CC-2026-..."
                className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 font-mono text-sm outline-none focus:border-indigo-500"
              />
            </div>

            <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-8 text-center hover:border-indigo-400">
              <FileText className="h-8 w-8 text-indigo-600" />
              <span className="mt-2 text-sm font-semibold text-slate-800">
                {uploadedFile ? uploadedFile.name : t('verify:page.pdfUploadTitle')}
              </span>
              <span className="mt-1 text-xs text-slate-500">{t('verify:page.pdfUploadSubtitle')}</span>
              <input
                type="file"
                accept=".pdf,application/pdf"
                className="hidden"
                onChange={(e) => setUploadedFile(e.target.files?.[0] || null)}
              />
            </label>

            <button
              type="submit"
              disabled={loading || !uploadedFile}
              className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {loading ? t('verify:page.verifyingBtn') : t('verify:page.verifyPdfBtn')}
            </button>
          </form>
        )}

        {activeMode === 'qr-image' && (
          <QrImageUploadBox
            onQrResolved={handleQrResolved}
            onError={(msg) => setErrorMsg(msg)}
          />
        )}
      </div>

      {/* Verification Pipeline */}
      <VerificationProgressStepper loading={loading} steps={result?.verificationSteps || []} />

      {/* Final Result */}
      <VerificationResultCard
        result={result}
        onSwitchToPdfUpload={() => setActiveMode('pdf')}
        onReset={handleReset}
      />
    </div>
  )
}
