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
import api from '../services/api'
import StatusBadge from '../components/common/StatusBadge'
import { formatUtcTimestamp } from '../utils/verifyMapping'

export default function ReceiptValidationPage() {
  const { receiptCode: paramCode } = useParams()
  const navigate = useNavigate()
  const [inputCode, setInputCode] = useState(paramCode || '')
  const [receipt, setReceipt] = useState(null)
  const [loading, setLoading] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  const validateReceipt = useCallback(async (codeToLookup) => {
    const clean = (codeToLookup || '').trim()
    if (!clean) {
      setErrorMsg('Enter a Verification Receipt ID (for example, CC-RCP-...) to validate.')
      return
    }
    setErrorMsg('')
    setLoading(true)
    try {
      const { data } = await api.get(`/verifications/public/receipts/${encodeURIComponent(clean)}`)
      setReceipt(data)
    } catch (err) {
      setReceipt(null)
      setErrorMsg(err.message || 'Verification receipt could not be found or validated.')
    } finally {
      setLoading(false)
    }
  }, [])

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
      setErrorMsg('Enter a Verification Receipt ID first.')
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
      const pdfRes = await api.get(
        `/verifications/public/receipts/${encodeURIComponent(receipt.receipt_code)}/pdf`,
        { responseType: 'blob' },
      )
      const blobUrl = URL.createObjectURL(new Blob([pdfRes.data], { type: 'application/pdf' }))
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = `CertiChain_Receipt_${receipt.receipt_code}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000)
    } catch (err) {
      setErrorMsg(err.message || 'Unable to download verification receipt PDF.')
    } finally {
      setDownloading(false)
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link
            to="/verify"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-indigo-700 hover:text-indigo-800"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Certificate Verification
          </Link>
          <h1 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            Verification Receipt Validator
          </h1>
          <p className="mt-1 text-sm text-slate-600">
            Verify the cryptographic HMAC-SHA256 integrity of a downloaded CertiChain Verification Receipt and compare its
            historical snapshot against live credential status.
          </p>
        </div>
      </div>

      {/* Receipt Lookup Box */}
      <form
        onSubmit={handleSubmit}
        className="rounded-3xl border border-slate-200 bg-white p-5 sm:p-6 shadow-xs space-y-3"
      >
        <label htmlFor="receipt-id-input" className="block text-xs font-bold uppercase tracking-wider text-slate-600">
          Enter Receipt Identifier
        </label>
        <div className="flex flex-col gap-3 sm:flex-row">
          <div className="relative flex-1">
            <Search className="absolute top-3 left-3.5 h-4 w-4 text-slate-400" />
            <input
              id="receipt-id-input"
              type="text"
              value={inputCode}
              onChange={(e) => setInputCode(e.target.value)}
              placeholder="RCP-2026-..."
              className="w-full rounded-xl border border-slate-300 py-2.5 pr-4 pl-10 font-mono text-sm outline-none focus:border-indigo-500"
            />
          </div>
          <button
            type="submit"
            disabled={loading}
            className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {loading ? 'Validating Receipt...' : 'Validate Receipt'}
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
                      ? 'RECEIPT AUTHENTIC & UNMODIFIED'
                      : 'RECEIPT TAMPERING DETECTED'}
                  </h2>
                  <p className="mt-1 text-sm">{receipt.authenticity_message}</p>
                </div>
              </div>

              <div className="text-xs sm:text-right">
                <p className="font-semibold uppercase tracking-wide text-[10px]">Receipt Code</p>
                <p className="font-mono font-bold">{receipt.receipt_code}</p>
                <p className="mt-1 text-[11px] opacity-80">Downloads recorded: {receipt.download_count}</p>
              </div>
            </div>
          </div>

          <div className="space-y-5 p-6">
            {/* Status Changed Since Receipt Banner */}
            {receipt.status_changed_since_receipt && (
              <div
                role="status"
                className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950"
              >
                <div className="flex items-start gap-2.5">
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
                  <div>
                    <p className="font-bold">Credential Status Changed Since This Receipt Was Issued</p>
                    <p className="mt-0.5">
                      Historical receipt snapshot ({formatUtcTimestamp(receipt.verified_at)}):{' '}
                      <strong>{receipt.historical_label}</strong>. Current live status (
                      {formatUtcTimestamp(receipt.live_checked_at)}):{' '}
                      <strong>{receipt.current_certificate_label}</strong>.
                    </p>
                    {receipt.current_certificate_message && (
                      <p className="mt-1 opacity-90">{receipt.current_certificate_message}</p>
                    )}
                  </div>
                </div>
                {receipt.certificate_code && (
                  <Link
                    to={`/verify/${encodeURIComponent(receipt.certificate_code)}`}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-amber-800 px-3 py-1.5 font-semibold text-white hover:bg-amber-900 shrink-0"
                  >
                    Run Live Check
                    <ExternalLink className="h-3.5 w-3.5" />
                  </Link>
                )}
              </div>
            )}

            {/* Live vs Historical Comparison Grid */}
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-2xl border border-slate-200 bg-slate-50/80 p-4 space-y-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Historical Receipt Snapshot
                </p>
                <StatusBadge status={receipt.historical_status} />
                <p className="text-xs text-slate-700">
                  Recorded at: <span className="font-mono">{formatUtcTimestamp(receipt.verified_at)}</span>
                </p>
                <p className="text-xs text-slate-600">
                  Document Integrity:{' '}
                  <StatusBadge status={receipt.document_integrity_status} className="ml-1" />
                </p>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-slate-50/80 p-4 space-y-2">
                <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Current Live Status
                </p>
                {receipt.current_certificate_status ? (
                  <>
                    <StatusBadge status={receipt.current_certificate_status} />
                    <p className="text-xs text-slate-700">
                      Checked live at:{' '}
                      <span className="font-mono">{formatUtcTimestamp(receipt.live_checked_at)}</span>
                    </p>
                    <p className="text-xs text-slate-600">{receipt.current_certificate_message}</p>
                  </>
                ) : (
                  <p className="text-xs text-slate-500">
                    No credential ID linked to this receipt snapshot.
                  </p>
                )}
              </div>
            </div>

            {/* Credential & Cryptographic Proof Details */}
            <dl className="grid gap-4 rounded-2xl border border-slate-200 bg-slate-50/60 p-5 text-xs sm:grid-cols-2">
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">Certificate ID</dt>
                <dd className="mt-1 font-mono font-bold text-slate-900">
                  {receipt.certificate_code || 'Not Identified'}
                </dd>
              </div>
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">Masked Student Name</dt>
                <dd className="mt-1 font-semibold text-slate-900">{receipt.masked_student_name || 'Not Disclosed'}</dd>
              </div>
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">Issuing Institution</dt>
                <dd className="mt-1 font-semibold text-slate-900">{receipt.institution_name || '—'}</dd>
              </div>
              <div>
                <dt className="font-semibold uppercase tracking-wide text-slate-500">Blockchain Network</dt>
                <dd className="mt-1 font-semibold text-slate-900">
                  {receipt.network_name
                    ? `${receipt.network_name} (Chain ${receipt.chain_id || '—'}, Block #${receipt.block_number ?? '—'})`
                    : 'Not Anchored'}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-semibold uppercase tracking-wide text-slate-500">Transaction Hash</dt>
                <dd className="mt-1 font-mono text-[11px] text-slate-800 break-all">
                  {receipt.tx_hash || 'Not Available'}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-semibold uppercase tracking-wide text-slate-500">
                  Canonical Snapshot SHA-256 Digest
                </dt>
                <dd className="mt-1 font-mono text-[11px] text-slate-800 break-all">
                  {receipt.snapshot_hash_sha256}
                </dd>
              </div>
              <div className="sm:col-span-2">
                <dt className="font-semibold uppercase tracking-wide text-slate-500">Server HMAC Signature</dt>
                <dd className="mt-1 font-mono text-[11px] text-slate-800 break-all">{receipt.signature_hmac}</dd>
              </div>
            </dl>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  onClick={handleDownloadPdf}
                  disabled={downloading}
                  className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
                >
                  <Download className="h-4 w-4" />
                  {downloading ? 'Downloading PDF...' : 'Download Receipt PDF'}
                </button>
                {receipt.certificate_code && (
                  <Link
                    to={`/verify/${encodeURIComponent(receipt.certificate_code)}`}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Receipt className="h-3.5 w-3.5" />
                    Re-verify Certificate Live
                  </Link>
                )}
              </div>

              <p className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
                <Lock className="h-3.5 w-3.5" />
                Preserves immutable snapshot integrity without exposing private PII.
              </p>
            </div>

            {receipt.is_development_network && (
              <p className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2 text-[11px] text-amber-900">
                <strong>Development Network Notice:</strong> This receipt records verification against a local
                development Ethereum network (Chain ID {receipt.chain_id || 31337}).
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
