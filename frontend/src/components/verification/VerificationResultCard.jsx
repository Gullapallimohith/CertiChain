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
import api from '../../services/api'
import StatusBadge from '../common/StatusBadge'
import { formatUtcTimestamp } from '../../utils/verifyMapping'

const STATUS_PRESENTATION = {
  DOCUMENT_INTEGRITY_VERIFIED: {
    heading: 'VERIFIED',
    badgeLabel: 'Blockchain & PDF Verified',
    explanation:
      'The certificate is registered on the blockchain and its uploaded document matches the registered hash.',
    toneClass: 'border-emerald-300 bg-emerald-50/90 text-emerald-950',
    iconBgClass: 'bg-emerald-600 text-white',
    pillClass: 'bg-emerald-100 text-emerald-900 border-emerald-300',
    Icon: ShieldCheck,
  },
  BLOCKCHAIN_REGISTRATION_CONFIRMED: {
    heading: 'VERIFIED — UPLOAD PDF TO CHECK FILE',
    badgeLabel: 'Blockchain Confirmed (PDF Not Checked)',
    explanation:
      'Blockchain registration confirmed. Upload the original PDF to verify document integrity.',
    toneClass: 'border-emerald-300 bg-emerald-50/75 text-emerald-950',
    iconBgClass: 'bg-emerald-600 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300',
    Icon: ShieldCheck,
  },
  DOCUMENT_HASH_MISMATCH: {
    heading: 'TAMPERED',
    badgeLabel: 'Hash Mismatch Detected',
    explanation:
      'The uploaded document does not match the original certificate registered on the blockchain.',
    toneClass: 'border-rose-300 bg-rose-50/95 text-rose-950',
    iconBgClass: 'bg-rose-600 text-white',
    pillClass: 'bg-rose-100 text-rose-900 border-rose-300',
    Icon: ShieldAlert,
  },
  CERTIFICATE_REVOKED: {
    heading: 'REVOKED',
    badgeLabel: 'Officially Revoked',
    explanation: 'This certificate has been officially revoked and is no longer valid.',
    toneClass: 'border-red-300 bg-red-50/95 text-red-950',
    iconBgClass: 'bg-red-600 text-white',
    pillClass: 'bg-red-100 text-red-900 border-red-300',
    Icon: Ban,
  },
  BLOCKCHAIN_REGISTRATION_PENDING: {
    heading: 'PENDING',
    badgeLabel: 'Awaiting Blockchain Confirmation',
    explanation: 'This certificate is awaiting institutional verification or blockchain confirmation.',
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300',
    Icon: Clock,
  },
  PENDING_BLOCKCHAIN_REGISTRATION: {
    heading: 'PENDING',
    badgeLabel: 'Awaiting Blockchain Confirmation',
    explanation: 'This certificate is awaiting institutional verification or blockchain confirmation.',
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300',
    Icon: Clock,
  },
  INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN: {
    heading: 'PENDING',
    badgeLabel: 'Institution Verified • Blockchain Pending',
    explanation: 'This certificate is awaiting institutional verification or blockchain confirmation.',
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-sky-100 text-sky-900 border-sky-300',
    Icon: Clock,
  },
  LEGACY_VERIFICATION_PENDING: {
    heading: 'PENDING',
    badgeLabel: 'Institutional Review Pending',
    explanation: 'This certificate is awaiting institutional verification or blockchain confirmation.',
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950',
    iconBgClass: 'bg-amber-500 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300',
    Icon: Clock,
  },
  CERTIFICATE_NOT_FOUND: {
    heading: 'NOT FOUND',
    badgeLabel: 'No Matching Record',
    explanation: 'No matching certificate record was found in CertiChain.',
    toneClass: 'border-slate-300 bg-slate-50 text-slate-900',
    iconBgClass: 'bg-slate-600 text-white',
    pillClass: 'bg-slate-200 text-slate-800 border-slate-300',
    Icon: HelpCircle,
  },
  BLOCKCHAIN_TEMPORARILY_UNAVAILABLE: {
    heading: 'VERIFICATION UNAVAILABLE',
    badgeLabel: 'Service Temporarily Unavailable',
    explanation: 'Verification could not be completed because a required service is temporarily unavailable.',
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950',
    iconBgClass: 'bg-amber-600 text-white',
    pillClass: 'bg-amber-100 text-amber-900 border-amber-300',
    Icon: AlertTriangle,
  },
  VERIFICATION_REQUIRES_RECONCILIATION: {
    heading: 'VERIFICATION UNAVAILABLE',
    badgeLabel: 'Reconciliation Required',
    explanation: 'Verification could not be completed because a required service is temporarily unavailable.',
    toneClass: 'border-amber-300 bg-amber-50/90 text-amber-950',
    iconBgClass: 'bg-amber-600 text-white',
    pillClass: 'bg-orange-100 text-orange-900 border-orange-300',
    Icon: AlertTriangle,
  },
  LEGACY_VERIFICATION_REJECTED: {
    heading: 'REJECTED',
    badgeLabel: 'Legacy Claim Rejected',
    explanation: 'This legacy certificate claim was rejected during institutional review.',
    toneClass: 'border-rose-300 bg-rose-50/95 text-rose-950',
    iconBgClass: 'bg-rose-600 text-white',
    pillClass: 'bg-rose-100 text-rose-900 border-rose-300',
    Icon: ShieldAlert,
  },
}

function getPresentation(result) {
  return (
    STATUS_PRESENTATION[result?.verificationStatus] || {
      heading: result?.verificationLabel || 'VERIFICATION STATUS',
      badgeLabel: result?.verificationStatus || 'Status',
      explanation: result?.message || 'Review the verification details below.',
      toneClass: 'border-slate-300 bg-slate-50 text-slate-900',
      iconBgClass: 'bg-slate-600 text-white',
      pillClass: 'bg-slate-200 text-slate-800 border-slate-300',
      Icon: HelpCircle,
    }
  )
}

export default function VerificationResultCard({
  result,
  onSwitchToPdfUpload,
  onReset,
  onReceiptGenerated,
}) {
  const [showAdvanced, setShowAdvanced] = useState(false)
  const [receiptLoading, setReceiptLoading] = useState(false)
  const [receiptError, setReceiptError] = useState('')
  const [issuedReceipt, setIssuedReceipt] = useState(null)

  useEffect(() => {
    setIssuedReceipt(null)
    setReceiptError('')
    setShowAdvanced(false)
  }, [result?.certificateCode, result?.verifiedAt, result?.verificationStatus])

  if (!result) return null

  const pres = getPresentation(result)
  const BannerIcon = pres.Icon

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

      const pdfRes = await api.get(`/verifications/public/receipts/${encodeURIComponent(receipt.receipt_code)}/pdf`, {
        responseType: 'blob',
      })
      const blobUrl = URL.createObjectURL(new Blob([pdfRes.data], { type: 'application/pdf' }))
      const anchor = document.createElement('a')
      anchor.href = blobUrl
      anchor.download = `CertiChain_Receipt_${receipt.receipt_code}.pdf`
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000)
    } catch (err) {
      setReceiptError(err.message || 'Unable to generate verification receipt.')
    } finally {
      setReceiptLoading(false)
    }
  }

  return (
    <section
      id="verification-result"
      aria-label="Certificate verification result"
      className="overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-sm"
    >
      {/* Prominent Result Banner */}
      <div className={`border-b p-6 sm:p-7 ${pres.toneClass}`}>
        <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-4">
            <div className={`flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl shadow-xs ${pres.iconBgClass}`}>
              <BannerIcon className="h-8 w-8" aria-hidden="true" />
            </div>
            <div className="space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider ${pres.pillClass}`}>
                  {pres.badgeLabel}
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
              <h2 className="text-2xl font-extrabold tracking-tight sm:text-3xl">{pres.heading}</h2>
              <p className="text-sm font-medium opacity-95">{pres.explanation}</p>
              {result.message && result.message !== pres.explanation && (
                <p className="text-xs opacity-80">{result.message}</p>
              )}
            </div>
          </div>

          <div className="shrink-0 text-left sm:text-right text-xs opacity-85">
            <p className="font-semibold uppercase tracking-wide text-[10px]">Verified (UTC)</p>
            <p className="mt-0.5 font-mono font-semibold">{formatUtcTimestamp(result.verifiedAt)}</p>
          </div>
        </div>
      </div>

      {/* Main Details */}
      <div className="space-y-5 p-6 sm:p-7">
        {/* Specific Governance Callouts */}
        {result.isRevoked && (
          <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-xs text-red-900 space-y-1">
            <p className="font-bold">Revocation Information</p>
            <p>
              Revoked At: <span className="font-mono font-semibold">{formatUtcTimestamp(result.revokedAt)}</span>
              {result.revocationReasonCategory ? ` • Category: ${result.revocationReasonCategory}` : ''}
            </p>
            {result.revocationTxHash && (
              <p className="break-all font-mono text-[11px]">Revocation Tx: {result.revocationTxHash}</p>
            )}
          </div>
        )}

        {result.isSuperseded && result.supersededByCode && (
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-950">
            <div>
              <p className="font-bold">Controlled Certificate Replacement Recorded</p>
              <p className="mt-0.5">
                This credential was superseded by replacement Certificate ID{' '}
                <code className="font-mono font-bold">{result.supersededByCode}</code>.
              </p>
            </div>
            <Link
              to={`/verify/${encodeURIComponent(result.supersededByCode)}`}
              className="inline-flex items-center gap-1.5 rounded-xl bg-orange-700 px-3 py-1.5 font-semibold text-white hover:bg-orange-800 shrink-0"
            >
              Verify Replacement
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
          </div>
        )}

        {result.verificationStatus === 'BLOCKCHAIN_REGISTRATION_CONFIRMED' && !result.pdfChecked && onSwitchToPdfUpload && (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 text-xs text-indigo-950">
            <div>
              <p className="font-bold">Document Integrity Not Yet Checked</p>
              <p className="mt-0.5 text-indigo-900/90">
                QR scans and ID lookups verify the on-chain registry only. Upload the presented PDF to confirm its
                exact SHA-256 bytes match the blockchain record.
              </p>
            </div>
            <button
              type="button"
              onClick={onSwitchToPdfUpload}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-700 shrink-0"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload PDF to Check Integrity
            </button>
          </div>
        )}

        {/* Core Credential & Status Grid */}
        <dl className="grid gap-4 rounded-2xl border border-slate-200 bg-slate-50/70 p-5 text-sm sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Certificate ID</dt>
            <dd className="mt-1 font-mono text-xs font-bold text-slate-900 break-all">
              {result.certificateCode || 'Not Identified'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Certificate Origin</dt>
            <dd className="mt-1 font-semibold text-slate-800">
              {result.originLabel ||
                (String(result.credentialOrigin || '').startsWith('LEGACY')
                  ? 'Legacy Certificate'
                  : 'Native Credential')}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Certificate Type</dt>
            <dd className="mt-1 font-semibold text-slate-800">{result.certificateType || '—'}</dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Masked Student Name</dt>
            <dd className="mt-1 font-semibold text-slate-900">{result.maskedStudentName || 'Protected / Not Disclosed'}</dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Issuing Institution</dt>
            <dd className="mt-1 flex flex-wrap items-center gap-2 font-semibold text-slate-900">
              <span>{result.institutionName || '—'}</span>
              {result.institutionStatus && <StatusBadge status={result.institutionStatus} />}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Degree or Program</dt>
            <dd className="mt-1 font-semibold text-slate-800">
              {result.degreeOrCourse || result.certificateTitle || '—'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Certificate Issue Date</dt>
            <dd className="mt-1 font-semibold text-slate-800">{result.issueDate || 'Not Recorded'}</dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Institutional Verification</dt>
            <dd className="mt-1">
              <StatusBadge status={result.institutionalVerificationStatus || 'UNKNOWN'} />
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Blockchain Registration</dt>
            <dd className="mt-1">
              <StatusBadge status={result.blockchainRegistrationStatus || (result.onChainAnchored ? 'CONFIRMED' : 'NOT_REGISTERED')} />
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Document Integrity</dt>
            <dd className="mt-1">
              <StatusBadge status={result.documentIntegrityStatus || (result.pdfChecked ? 'VERIFIED' : 'NOT_CHECKED')} />
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Blockchain Network</dt>
            <dd className="mt-1 font-semibold text-slate-800">
              {result.networkName ? `${result.networkName} (Chain ${result.chainId || '—'})` : 'Not Connected'}
            </dd>
          </div>
          <div>
            <dt className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">Block Number</dt>
            <dd className="mt-1 font-mono text-xs font-semibold text-slate-800">
              {result.blockNumber ?? 'Not Anchored'}
            </dd>
          </div>
        </dl>

        {/* Collapsible Advanced Blockchain & Cryptographic Metadata */}
        <div className="rounded-2xl border border-slate-200 bg-white">
          <button
            type="button"
            aria-expanded={showAdvanced}
            onClick={() => setShowAdvanced((v) => !v)}
            className="flex w-full items-center justify-between px-4 py-3 text-left text-xs font-bold text-slate-700 hover:bg-slate-50"
          >
            <span>Advanced Blockchain &amp; Cryptographic Details</span>
            {showAdvanced ? <ChevronUp className="h-4 w-4 text-slate-500" /> : <ChevronDown className="h-4 w-4 text-slate-500" />}
          </button>

          {showAdvanced && (
            <div className="border-t border-slate-100 px-4 py-4 space-y-3 text-xs">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="font-semibold text-slate-500">Transaction Hash</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all">
                    {result.txHash || 'Not Registered On-Chain'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">Smart Contract Address</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all">
                    {result.contractAddress || 'Not Configured'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">Registered SHA-256 Hash</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all">
                    {result.registeredHashSha256 || 'Not Recorded'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">Uploaded PDF SHA-256 Hash</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800 break-all">
                    {result.uploadedPdfSha256 || 'No PDF uploaded in this check'}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">On-Chain Anchor Timestamp (UTC)</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800">
                    {formatUtcTimestamp(result.blockchainRegisteredAt)}
                  </p>
                </div>
                <div>
                  <p className="font-semibold text-slate-500">Verification Timestamp (UTC)</p>
                  <p className="mt-0.5 font-mono text-[11px] text-slate-800">
                    {formatUtcTimestamp(result.verifiedAt)}
                  </p>
                </div>
              </div>
              {result.originalCertificateNumber && (
                <p className="text-[11px] text-slate-600">
                  Original Legacy Certificate Reference:{' '}
                  <code className="rounded bg-slate-100 px-1.5 py-0.5 font-mono">{result.originalCertificateNumber}</code>
                </p>
              )}
            </div>
          )}
        </div>

        {/* Receipt Confirmation / Errors */}
        {receiptError && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
            {receiptError}
          </div>
        )}

        {issuedReceipt && (
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between rounded-2xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950">
            <div className="flex items-start gap-2.5">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-700" />
              <div>
                <p className="font-bold">
                  Verification Receipt Issued:{' '}
                  <code className="rounded bg-white/80 px-1.5 py-0.5 font-mono text-emerald-900">
                    {issuedReceipt.receipt_code}
                  </code>
                </p>
                <p className="mt-0.5 text-[11px] text-emerald-900/80">
                  Signed with HMAC-SHA256 snapshot integrity. Historical outcome remains preserved even if credential
                  status changes later.
                </p>
              </div>
            </div>
            <Link
              to={`/receipts/${encodeURIComponent(issuedReceipt.receipt_code)}`}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-emerald-300 bg-white px-3 py-1.5 font-semibold text-emerald-800 hover:bg-emerald-50 shrink-0"
            >
              <Receipt className="h-3.5 w-3.5" />
              Validate Receipt
            </Link>
          </div>
        )}

        {/* Prominent Primary Actions */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={handleDownloadReceipt}
              disabled={receiptLoading}
              className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-5 py-2.5 text-sm font-semibold text-white shadow-xs hover:bg-slate-800 disabled:opacity-60"
            >
              <Download className="h-4 w-4" />
              {receiptLoading ? 'Generating Receipt PDF...' : 'Download Verification Receipt'}
            </button>

            {onReset && (
              <button
                type="button"
                onClick={onReset}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Verify Another Certificate
              </button>
            )}
          </div>

          <p className="inline-flex items-center gap-1.5 text-[11px] text-slate-500">
            <Lock className="h-3.5 w-3.5 text-slate-400" />
            Privacy-preserving disclosure &bull; Platform authorization is distinct from government accreditation.
          </p>
        </div>

        {result.isDevelopmentNetwork && (
          <p className="rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2 text-[11px] text-amber-900">
            <strong>Development Blockchain Notice:</strong> Verified against local development Ethereum node (Chain ID{' '}
            {result.chainId || 31337}). Not an official mainnet or government accreditation proof.
          </p>
        )}
      </div>
    </section>
  )
}
