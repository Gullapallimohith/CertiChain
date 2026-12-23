import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Search, Upload, QrCode, ShieldCheck, FileText, ImagePlus, Activity, Receipt } from 'lucide-react'
import api from '../services/api'
import VerificationResultCard from '../components/verification/VerificationResultCard'
import VerificationProgressStepper from '../components/verification/VerificationProgressStepper'
import QrScannerPanel, { QrImageUploadBox } from '../components/verification/QrScannerPanel'
import StatusBadge from '../components/common/StatusBadge'
import { normalizeVerifyPayload } from '../utils/verifyMapping'

const VERIFICATION_MODES = [
  { id: 'id', label: 'Enter Certificate ID', icon: Search },
  { id: 'camera', label: 'Scan QR Code', icon: QrCode },
  { id: 'pdf', label: 'Upload Certificate PDF', icon: Upload },
  { id: 'qr-image', label: 'Upload QR Code Image', icon: ImagePlus },
]

export default function PublicVerifyPage() {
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

  const runLiveLookup = useCallback(async (codeToCheck, method = 'ID_LOOKUP') => {
    setErrorMsg('')
    const normalized = (codeToCheck || '').trim()
    if (!normalized) {
      setErrorMsg('Enter a CertiChain Certificate ID first.')
      return
    }

    setLoading(true)
    try {
      const { data } = await api.get(`/verifications/public/${encodeURIComponent(normalized)}`, {
        params: { method },
      })
      setResult(normalizeVerifyPayload(data))
      setPdfCertCode(normalized)
    } catch (err) {
      setErrorMsg(err.message || 'Verification failed due to a network or server error.')
    } finally {
      setLoading(false)
    }
  }, [])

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
      setErrorMsg('Select a .pdf certificate file first.')
      return
    }
    setErrorMsg('')
    setLoading(true)
    try {
      const formData = new FormData()
      formData.append('file', uploadedFile)
      if (pdfCertCode.trim()) {
        formData.append('certificate_code', pdfCertCode.trim())
      }
      const { data } = await api.post('/verifications/public/verify-pdf', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setResult(normalizeVerifyPayload(data))
    } catch (err) {
      setErrorMsg(err.message || 'PDF verification failed.')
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
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            <ShieldCheck className="h-4 w-4" />
            Zero Gas • No Login Required • Privacy-Preserving Public Disclosure
          </div>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            Public Certificate Verification
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            Verify academic and legacy credentials live against PostgreSQL and{' '}
            <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">CertificateRegistry</code> using an ID,
            live camera QR scan, PDF upload, or QR image upload.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Link
            to="/receipts"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:bg-slate-50"
          >
            <Receipt className="h-4 w-4 text-indigo-600" />
            Validate Receipt
          </Link>

          {chainHealth && (
            <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs shadow-xs">
              <Activity className="h-4 w-4 text-indigo-600" />
              <div>
                <p className="font-semibold text-slate-700">
                  Chain {chainHealth.expected_chain_id} ({chainHealth.network_name})
                </p>
                <StatusBadge status={chainHealth.status_label} className="mt-0.5" />
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 4 Verification Methods */}
      <div className="rounded-3xl border border-slate-200 bg-white p-5 sm:p-6 shadow-xs space-y-5">
        <div role="tablist" aria-label="Verification methods" className="grid grid-cols-2 gap-2 border-b border-slate-100 pb-4 sm:grid-cols-4">
          {VERIFICATION_MODES.map((tab) => {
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
                className={`inline-flex items-center justify-center gap-1.5 rounded-xl px-2.5 py-2.5 text-[11px] sm:px-3 sm:text-xs font-semibold transition text-center leading-tight ${
                  selected
                    ? 'bg-indigo-600 text-white shadow-xs'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{tab.label}</span>
              </button>
            )
          })}
        </div>

        {errorMsg && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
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
                <Search className="absolute top-3 left-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  aria-label="Certificate ID"
                  value={queryCode}
                  onChange={(e) => setQueryCode(e.target.value)}
                  placeholder="Enter Certificate ID (e.g., CC-2026-... or CC-LEG-2026-...)"
                  className="w-full rounded-xl border border-slate-300 py-2.5 pr-4 pl-10 font-mono text-sm outline-none focus:border-indigo-500"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {loading ? 'Verifying...' : 'Verify Certificate'}
              </button>
            </div>
            <p className="text-[11px] text-slate-500">
              Supports native CertiChain IDs and institution-verified Legacy Certificate IDs. Upload the original PDF to
              verify exact file integrity.
            </p>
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
                Certificate ID (Optional — include to check a modified PDF against a specific credential)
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
                {uploadedFile ? uploadedFile.name : 'Select or drop a certificate PDF file (.pdf)'}
              </span>
              <span className="mt-1 text-xs text-slate-500">
                SHA-256 hash is computed cleanly against CertificateRegistry; uploaded verification PDFs are never
                stored on disk.
              </span>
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
              {loading ? 'Checking PDF Hash On-Chain...' : 'Verify Uploaded PDF Integrity'}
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
