import {
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Clock,
  HelpCircle,
  ShieldAlert,
  Building2,
  Lock,
  WifiOff,
  FileCheck2,
  Copy,
  Upload,
} from 'lucide-react'
import StatusBadge from '../common/StatusBadge'

const STATUS_META = {
  BLOCKCHAIN_REGISTRATION_CONFIRMED: {
    title: 'Blockchain Registration Confirmed',
    tone: 'emerald',
    icon: CheckCircle2,
  },
  DOCUMENT_INTEGRITY_VERIFIED: {
    title: 'Document Integrity Verified',
    tone: 'emerald',
    icon: FileCheck2,
  },
  VERIFIED: {
    title: 'Blockchain Registration Confirmed',
    tone: 'emerald',
    icon: CheckCircle2,
  },
  DOCUMENT_HASH_MISMATCH: {
    title: 'Document Hash Mismatch',
    tone: 'rose',
    icon: ShieldAlert,
  },
  TAMPERED: {
    title: 'Document Hash Mismatch',
    tone: 'rose',
    icon: ShieldAlert,
  },
  CERTIFICATE_REVOKED: {
    title: 'Certificate Revoked',
    tone: 'red',
    icon: AlertTriangle,
  },
  REVOKED: {
    title: 'Certificate Revoked',
    tone: 'red',
    icon: AlertTriangle,
  },
  CERTIFICATE_SUPERSEDED: {
    title: 'Certificate Superseded',
    tone: 'amber',
    icon: AlertTriangle,
  },
  BLOCKCHAIN_REGISTRATION_PENDING: {
    title: 'Blockchain Registration Pending',
    tone: 'amber',
    icon: Clock,
  },
  PENDING_BLOCKCHAIN_REGISTRATION: {
    title: 'Blockchain Registration Pending',
    tone: 'amber',
    icon: Clock,
  },
  VERIFICATION_REQUIRES_RECONCILIATION: {
    title: 'Verification Requires Reconciliation',
    tone: 'amber',
    icon: AlertTriangle,
  },
  INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN: {
    title: 'Institution-Verified Legacy (Blockchain Pending)',
    tone: 'amber',
    icon: Clock,
  },
  LEGACY_VERIFICATION_PENDING: {
    title: 'Legacy Certificate — Institutional Review Pending',
    tone: 'amber',
    icon: Clock,
  },
  LEGACY_VERIFICATION_REJECTED: {
    title: 'Legacy Verification Rejected',
    tone: 'rose',
    icon: XCircle,
  },
  BLOCKCHAIN_TEMPORARILY_UNAVAILABLE: {
    title: 'Blockchain Temporarily Unavailable',
    tone: 'slate',
    icon: WifiOff,
  },
  CERTIFICATE_NOT_FOUND: {
    title: 'Certificate Not Found',
    tone: 'slate',
    icon: HelpCircle,
  },
  UNREGISTERED: {
    title: 'Certificate Not Found',
    tone: 'slate',
    icon: HelpCircle,
  },
  INVALID: {
    title: 'Invalid Reference Format',
    tone: 'rose',
    icon: XCircle,
  },
}

const BANNER_TONES = {
  emerald: 'border-emerald-200 bg-emerald-50 text-emerald-950',
  rose: 'border-rose-200 bg-rose-50 text-rose-950',
  red: 'border-red-200 bg-red-50 text-red-950',
  amber: 'border-amber-200 bg-amber-50 text-amber-950',
  slate: 'border-slate-200 bg-slate-100 text-slate-900',
}

export default function VerificationResultCard({ result, onRequestConsent, onSwitchToPdfUpload }) {
  if (!result) return null

  const statusKey = result.verificationStatus || 'CERTIFICATE_NOT_FOUND'
  const meta = STATUS_META[statusKey] || STATUS_META.CERTIFICATE_NOT_FOUND
  const Icon = meta.icon || HelpCircle
  const showDetails =
    statusKey !== 'CERTIFICATE_NOT_FOUND' && statusKey !== 'UNREGISTERED' && statusKey !== 'INVALID'

  return (
    <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div
        className={`flex flex-col gap-3 border-b px-6 py-5 sm:flex-row sm:items-center sm:justify-between ${BANNER_TONES[meta.tone]}`}
      >
        <div className="flex items-start gap-3">
          <Icon className="mt-0.5 h-6 w-6 shrink-0" />
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-base font-bold">{result.verificationLabel || meta.title}</h3>
              <StatusBadge status={statusKey} />
            </div>
            <p className="mt-1 text-sm opacity-90">{result.message}</p>
          </div>
        </div>
        {(result.originLabel || result.credentialOrigin) && (
          <StatusBadge status={result.credentialOrigin || 'LEGACY_INSTITUTION_VERIFIED'} />
        )}
      </div>

      <div className="p-6 space-y-5">
        {(result.originLabel === 'Legacy Certificate' ||
          result.credentialOrigin === 'LEGACY_INSTITUTION_VERIFIED') && (
          <div className="rounded-xl border border-sky-200 bg-sky-50 px-4 py-3 text-xs text-sky-950 space-y-1">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-bold">
                Certificate Origin: {result.originLabel || 'Legacy Certificate'} (Pre-CertiChain Credential)
              </span>
              {result.originalCertificateNumber && (
                <span className="font-mono text-[11px] font-semibold">
                  Original No: {result.originalCertificateNumber}
                </span>
              )}
            </div>
            <p className="opacity-90">
              Institutional Validation:{' '}
              <strong>{result.institutionVerified ? 'Verified by Issuing Institution' : 'Pending Institutional Review'}</strong>
              {' \u2022 '}Blockchain Registration:{' '}
              <strong>{result.onChainAnchored ? 'Confirmed On-Chain' : 'Pending Blockchain Anchoring'}</strong>
            </p>
          </div>
        )}

        {result.institutionStatus === 'SUSPENDED' &&
          (statusKey === 'BLOCKCHAIN_REGISTRATION_CONFIRMED' ||
            statusKey === 'DOCUMENT_INTEGRITY_VERIFIED' ||
            statusKey === 'INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN' ||
            statusKey === 'BLOCKCHAIN_REGISTRATION_PENDING') && (
            <div className="rounded-xl border border-orange-200 bg-orange-50 px-4 py-3 text-xs text-orange-900">
              <strong>Issuer Status Notice:</strong> The issuing institution is currently <strong>Suspended</strong> from
              issuing new credentials. Previously issued certificates do not automatically become invalid unless
              individually revoked.
            </div>
          )}

        {statusKey === 'BLOCKCHAIN_REGISTRATION_CONFIRMED' && !result.pdfChecked && onSwitchToPdfUpload && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-xs text-indigo-950">
            <span>
              QR / ID lookup confirms the on-chain commitment, not physical document alterations. Upload the certificate
              PDF to verify exact SHA-256 byte integrity.
            </span>
            <button
              type="button"
              onClick={onSwitchToPdfUpload}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 font-semibold text-white hover:bg-indigo-700"
            >
              <Upload className="h-3.5 w-3.5" />
              Upload PDF for Hash Check
            </button>
          </div>
        )}

        {(statusKey === 'CERTIFICATE_REVOKED' || result.isRevoked) && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-950 space-y-1">
            <p className="font-bold">Official Revocation Notice</p>
            <p>
              <strong>Category:</strong> {result.revocationReasonCategory || 'Authorized Governance Revocation'}
              {result.revokedAt ? ` • Confirmed At: ${new Date(result.revokedAt).toLocaleString()}` : ''}
            </p>
            {result.revocationTxHash && (
              <p className="font-mono text-[11px] break-all">
                <strong>Revocation Tx Hash:</strong> {result.revocationTxHash}
              </p>
            )}
            <p className="text-[11px] opacity-90">
              Detailed internal administrative explanations are kept private in institutional governance records.
            </p>
          </div>
        )}

        {(result.isSuperseded || result.supersededByCode) && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950">
            <strong>Superseded Version Notice:</strong>{' '}
            {result.supersededByCode
              ? `This certificate version was superseded by updated credential ${result.supersededByCode}.`
              : 'This certificate version has been marked superseded by the issuing institution.'}
          </div>
        )}

        {showDetails ? (
          <>
            <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div className="rounded-xl bg-slate-50 p-3.5">
                <dt className="text-xs font-medium text-slate-500">Certificate ID</dt>
                <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">{result.certificateCode}</dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3.5">
                <dt className="text-xs font-medium text-slate-500">Masked Student Name (Public Default)</dt>
                <dd className="mt-1 text-sm font-semibold text-slate-900">{result.maskedStudentName || 'Masked'}</dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3.5">
                <dt className="text-xs font-medium text-slate-500">Degree / Course ({result.certificateType || 'CREDENTIAL'})</dt>
                <dd className="mt-1 text-sm font-semibold text-slate-900">{result.degreeOrCourse}</dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3.5">
                <dt className="text-xs font-medium text-slate-500">Issuing Institution</dt>
                <dd className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <Building2 className="h-4 w-4 text-indigo-600" />
                  {result.institutionName}
                </dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3.5">
                <dt className="text-xs font-medium text-slate-500">Issuance Date</dt>
                <dd className="mt-1 text-sm font-semibold text-slate-900">{result.issueDate}</dd>
              </div>
              <div className="rounded-xl bg-slate-50 p-3.5">
                <dt className="text-xs font-medium text-slate-500">Blockchain Registration Date</dt>
                <dd className="mt-1 text-xs font-semibold text-slate-800">
                  {result.blockchainRegisteredAt
                    ? new Date(result.blockchainRegisteredAt).toLocaleString()
                    : 'Pending Confirmation'}
                </dd>
              </div>
            </dl>

            {(result.txHash || result.uploadedPdfSha256) && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs space-y-2">
                {result.txHash && (
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-semibold text-slate-600">Transaction Hash: </span>
                      <span className="font-mono text-slate-900 break-all">{result.txHash}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => navigator.clipboard?.writeText(result.txHash)}
                      className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600"
                    >
                      <Copy className="h-3 w-3" />
                      Copy Tx
                    </button>
                  </div>
                )}
                <div className="flex flex-wrap gap-4 text-[11px] text-slate-600">
                  {result.blockNumber != null && (
                    <span>
                      <strong>Block:</strong> #{result.blockNumber}
                    </span>
                  )}
                  {result.networkName && (
                    <span>
                      <strong>Network:</strong> {result.networkName} (Chain ID {result.chainId})
                    </span>
                  )}
                  {result.verifiedAt && (
                    <span>
                      <strong>Verified At:</strong> {new Date(result.verifiedAt).toLocaleString()}
                    </span>
                  )}
                </div>
                {result.uploadedPdfSha256 && (
                  <p className="font-mono text-[11px] text-slate-700 break-all">
                    <strong>Uploaded PDF SHA-256:</strong> {result.uploadedPdfSha256}
                  </p>
                )}
              </div>
            )}
          </>
        ) : (
          <div className="rounded-xl bg-slate-50 p-4 text-sm text-slate-700 space-y-1">
            <p>
              Queried Reference:{' '}
              <span className="font-mono font-semibold">{result.certificateCode || 'Uploaded PDF'}</span>
            </p>
            {result.uploadedPdfSha256 && (
              <p className="font-mono text-xs text-slate-500 break-all">
                Uploaded PDF SHA-256: {result.uploadedPdfSha256}
              </p>
            )}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-3 text-xs text-slate-600">
          <div className="flex items-center gap-2">
            <Lock className="h-4 w-4 text-slate-500 shrink-0" />
            <span>
              Student PII is masked publicly by default. CertiChain authorization confirms platform onboarding, not
              government accreditation.
            </span>
          </div>
          {onRequestConsent && showDetails && (
            <button
              type="button"
              onClick={() => onRequestConsent(result)}
              className="font-semibold text-indigo-600 hover:underline"
            >
              Request Consent Disclosure
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
