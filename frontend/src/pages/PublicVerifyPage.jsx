import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Search, Upload, QrCode, ShieldCheck, FileText, Camera, Activity } from 'lucide-react'
import api from '../services/api'
import VerificationResultCard from '../components/verification/VerificationResultCard'
import StatusBadge from '../components/common/StatusBadge'

function normalizeVerifyPayload(data) {
  return {
    certificateCode: data.certificate_code,
    verificationStatus: data.verification_status,
    verificationLabel: data.verification_label,
    message: data.message,
    verificationMethod: data.verification_method,
    pdfChecked: Boolean(data.pdf_checked),
    uploadedPdfSha256: data.uploaded_pdf_sha256,
    maskedStudentName: data.masked_student_name,
    degreeOrCourse: data.degree_or_course,
    certificateTitle: data.certificate_title,
    certificateType: data.certificate_type,
    institutionName: data.institution_name,
    institutionStatus: data.institution_status,
    issueDate: data.issue_date,
    credentialOrigin: data.credential_origin,
    originLabel: data.origin_label,
    legacyStatus: data.legacy_status,
    institutionVerified: Boolean(data.institution_verified),
    originalCertificateNumber: data.original_certificate_number,
    onChainAnchored: Boolean(data.on_chain_anchored),
    blockchainRegisteredAt: data.blockchain_registered_at,
    txHash: data.tx_hash,
    blockNumber: data.block_number,
    networkName: data.network_name,
    chainId: data.chain_id,
    contractAddress: data.contract_address,
    isRevoked: Boolean(data.is_revoked),
    revokedAt: data.revoked_at,
    revocationReasonCategory: data.revocation_reason_category,
    revocationTxHash: data.revocation_tx_hash,
    isSuperseded: Boolean(data.is_superseded),
    supersededByCode: data.superseded_by_code,
    verifiedAt: data.verified_at,
  }
}

export default function PublicVerifyPage() {
  const { certificateCode: paramCode } = useParams()
  const [activeMode, setActiveMode] = useState('id')
  const [queryCode, setQueryCode] = useState(paramCode || '')
  const [pdfCertCode, setPdfCertCode] = useState(paramCode || '')
  const [qrInput, setQrInput] = useState('')
  const [uploadedFile, setUploadedFile] = useState(null)
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [chainHealth, setChainHealth] = useState(null)
  const [consentToast, setConsentToast] = useState('')

  useEffect(() => {
    api
      .get('/blockchain/health')
      .then((res) => setChainHealth(res.data))
      .catch(() => setChainHealth(null))
  }, [])

  const runLiveLookup = useCallback(async (codeToCheck, method = 'ID_LOOKUP') => {
    setConsentToast('')
    setErrorMsg('')
    const normalized = (codeToCheck || '').trim()
    if (!normalized) return

    setLoading(true)
    try {
      const { data } = await api.get(`/verifications/public/${encodeURIComponent(normalized)}`, {
        params: { method },
      })
      setResult(normalizeVerifyPayload(data))
      setPdfCertCode(normalized)
    } catch (err) {
      setErrorMsg(err.message || 'Verification check failed.')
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

  const handlePdfVerify = async (e) => {
    e.preventDefault()
    if (!uploadedFile) {
      setErrorMsg('Select a .pdf certificate file first.')
      return
    }
    setErrorMsg('')
    setConsentToast('')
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

  const handleQrParse = (e) => {
    e.preventDefault()
    const trimmed = qrInput.trim()
    const extracted = trimmed.includes('/verify/') ? trimmed.split('/verify/').pop().split('?')[0] : trimmed
    setQueryCode(extracted)
    runLiveLookup(extracted, 'QR_URL')
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-10 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            <ShieldCheck className="h-4 w-4" />
            Zero Gas • No Registration Required • Masked Public Disclosure
          </div>
          <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900">
            Public Blockchain Certificate Verification
          </h1>
          <p className="mt-1.5 text-sm text-slate-600">
            Verify credentials live against PostgreSQL and the Ethereum{' '}
            <code className="rounded bg-slate-100 px-1 py-0.5 text-xs">CertificateRegistry</code> smart contract using a
            Certificate ID, QR URL, or uploaded PDF file.
          </p>
        </div>

        {chainHealth && (
          <div className="flex items-center gap-2 rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-xs shadow-xs">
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

      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
        <div className="flex flex-wrap gap-2 border-b border-slate-100 pb-4">
          {[
            { id: 'id', label: 'Certificate ID Lookup', icon: Search },
            { id: 'pdf', label: 'Upload PDF (SHA-256 Integrity)', icon: Upload },
            { id: 'qr', label: 'QR URL / Payload Resolver', icon: QrCode },
          ].map((tab) => {
            const Icon = tab.icon
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveMode(tab.id)}
                className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                  activeMode === tab.id
                    ? 'bg-indigo-600 text-white'
                    : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                }`}
              >
                <Icon className="h-4 w-4" />
                {tab.label}
              </button>
            )
          })}
        </div>

        {errorMsg && (
          <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
            {errorMsg}
          </div>
        )}

        {activeMode === 'id' && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              runLiveLookup(queryCode, 'ID_LOOKUP')
            }}
            className="space-y-4"
          >
            <div className="flex flex-col gap-3 sm:flex-row">
              <div className="relative flex-1">
                <Search className="absolute top-3 left-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={queryCode}
                  onChange={(e) => setQueryCode(e.target.value)}
                  placeholder="Enter Certificate ID (e.g., CC-2026-INST-...)"
                  className="w-full rounded-xl border border-slate-300 py-2.5 pr-4 pl-10 font-mono text-sm outline-none focus:border-indigo-500"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {loading ? 'Querying Blockchain...' : 'Verify Certificate'}
              </button>
            </div>
          </form>
        )}

        {activeMode === 'pdf' && (
          <form onSubmit={handlePdfVerify} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700">
                Certificate ID (Optional — specify if checking a potentially modified PDF against a specific credential)
              </label>
              <input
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
                Computed in memory against registered CertificateRegistry SHA-256 hash; uploaded file is never stored.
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

        {activeMode === 'qr' && (
          <form onSubmit={handleQrParse} className="space-y-4">
            <div className="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
              <Camera className="mt-0.5 h-5 w-5 shrink-0 text-indigo-600" />
              <div>
                <p className="font-semibold text-slate-800">QR Verification URL Resolver</p>
                <p>
                  Paste a CertiChain QR URL (e.g., <code>http://localhost:5173/verify/CC-2026-...</code>) to resolve and
                  verify live against the blockchain.
                </p>
              </div>
            </div>
            <div className="flex flex-col gap-3 sm:flex-row">
              <input
                type="text"
                value={qrInput}
                onChange={(e) => setQrInput(e.target.value)}
                placeholder="Paste QR verification URL or Certificate ID"
                className="flex-1 rounded-xl border border-slate-300 px-3.5 py-2.5 font-mono text-sm outline-none focus:border-indigo-500"
              />
              <button
                type="submit"
                disabled={loading}
                className="rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                Resolve QR Link
              </button>
            </div>
          </form>
        )}
      </div>

      {consentToast && (
        <div className="rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-900">
          {consentToast}
        </div>
      )}

      <VerificationResultCard
        result={result}
        onSwitchToPdfUpload={() => setActiveMode('pdf')}
        onRequestConsent={(res) =>
          setConsentToast(
            `Consent workflow queued for ${res.certificateCode}: full identity fields remain masked without student consent.`,
          )
        }
      />
    </div>
  )
}
