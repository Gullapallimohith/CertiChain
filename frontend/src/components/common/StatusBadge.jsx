const TONE_CLASSES = {
  APPROVED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  VERIFIED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  BLOCKCHAIN_REGISTRATION_CONFIRMED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  DOCUMENT_INTEGRITY_VERIFIED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  CONFIRMED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  AUTHORIZED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  HEALTHY: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  RESOLVED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  ISSUED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  BLOCKCHAIN_REGISTERED: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  ACTIVE: 'bg-emerald-50 text-emerald-700 ring-emerald-600/20',
  GRADUATED: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  ALUMNI: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  BLOCKCHAIN_ISSUED: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  LEGACY_INSTITUTION_VERIFIED: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  INSTITUTION_VERIFIED: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  UNDER_REVIEW: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  ADDITIONAL_INFORMATION_REQUIRED: 'bg-amber-50 text-amber-800 ring-amber-600/25',
  LEGACY_VERIFICATION_PENDING: 'bg-amber-50 text-amber-800 ring-amber-600/25',
  BLOCKCHAIN_PENDING: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  LEGACY_VERIFICATION_REJECTED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  PENDING: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  PENDING_BLOCKCHAIN_REGISTRATION: 'bg-amber-50 text-amber-800 ring-amber-600/25',
  BLOCKCHAIN_REGISTRATION_PENDING: 'bg-amber-50 text-amber-800 ring-amber-600/25',
  PENDING_AUTH: 'bg-amber-50 text-amber-800 ring-amber-600/25',
  CONFIRMING: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  AWAITING_SIGNATURE: 'bg-indigo-50 text-indigo-700 ring-indigo-600/20',
  PENDING_ADMIN_APPROVAL: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  SUBMITTED: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  INVITED: 'bg-amber-50 text-amber-700 ring-amber-600/20',
  DEGRADED: 'bg-amber-50 text-amber-800 ring-amber-600/20',
  BLOCKCHAIN_TEMPORARILY_UNAVAILABLE: 'bg-slate-100 text-slate-800 ring-slate-500/25',
  UNAVAILABLE: 'bg-slate-100 text-slate-800 ring-slate-500/25',
  DRAFT: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  GENERATED: 'bg-sky-50 text-sky-700 ring-sky-600/20',
  UNLINKED: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  NOT_AUTHORIZED: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  NOT_SUBMITTED: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  ARCHIVED: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  WITHDRAWN: 'bg-slate-100 text-slate-600 ring-slate-500/20',
  SUSPENDED: 'bg-orange-50 text-orange-700 ring-orange-600/20',
  VERIFICATION_REQUIRES_RECONCILIATION: 'bg-orange-50 text-orange-800 ring-orange-600/25',
  RECONCILIATION_REQUIRED: 'bg-orange-50 text-orange-800 ring-orange-600/25',
  OPEN: 'bg-orange-50 text-orange-800 ring-orange-600/25',
  REJECTED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  FAILED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  REVOKED: 'bg-red-50 text-red-700 ring-red-600/20',
  CERTIFICATE_REVOKED: 'bg-red-50 text-red-700 ring-red-600/20',
  TAMPERED: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  DOCUMENT_HASH_MISMATCH: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  INVALID: 'bg-rose-50 text-rose-700 ring-rose-600/20',
  UNREGISTERED: 'bg-slate-100 text-slate-700 ring-slate-500/20',
  CERTIFICATE_NOT_FOUND: 'bg-slate-100 text-slate-700 ring-slate-500/20',
}

const LABELS = {
  BLOCKCHAIN_ISSUED: 'Digital Credential',
  BLOCKCHAIN_REGISTERED: 'Blockchain Registered',
  BLOCKCHAIN_REGISTRATION_CONFIRMED: 'Blockchain Registration Confirmed',
  DOCUMENT_INTEGRITY_VERIFIED: 'Document Integrity Verified',
  DOCUMENT_HASH_MISMATCH: 'Document Hash Mismatch',
  CERTIFICATE_REVOKED: 'Certificate Revoked',
  PENDING_BLOCKCHAIN_REGISTRATION: 'Blockchain Registration Pending',
  BLOCKCHAIN_REGISTRATION_PENDING: 'Blockchain Registration Pending',
  CERTIFICATE_NOT_FOUND: 'Certificate Not Found',
  BLOCKCHAIN_TEMPORARILY_UNAVAILABLE: 'Blockchain Temporarily Unavailable',
  VERIFICATION_REQUIRES_RECONCILIATION: 'Verification Requires Reconciliation',
  LEGACY_INSTITUTION_VERIFIED: 'Legacy Certificate',
  INSTITUTION_VERIFIED: 'Institution Verified',
  INSTITUTION_VERIFIED_PENDING_BLOCKCHAIN: 'Institution-Verified (Blockchain Pending)',
  LEGACY_VERIFICATION_PENDING: 'Legacy Review Pending',
  LEGACY_VERIFICATION_REJECTED: 'Legacy Verification Rejected',
  ADDITIONAL_INFORMATION_REQUIRED: 'Additional Info Required',
  BLOCKCHAIN_PENDING: 'Blockchain Pending',
  PENDING_ADMIN_APPROVAL: 'Pending Super Admin Approval',
  UNDER_REVIEW: 'Under Review',
}

export default function StatusBadge({ status, className = '' }) {
  const normalized = String(status || 'UNKNOWN').toUpperCase()
  const tone = TONE_CLASSES[normalized] || 'bg-slate-100 text-slate-700 ring-slate-500/20'
  const label = LABELS[normalized] || normalized.replaceAll('_', ' ')

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${tone} ${className}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current opacity-80" />
      {label}
    </span>
  )
}
