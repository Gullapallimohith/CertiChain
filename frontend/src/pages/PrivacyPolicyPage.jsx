import { Shield, Lock, Database } from 'lucide-react'

export default function PrivacyPolicyPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 space-y-8">
      <div className="space-y-2">
        <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
          <Shield className="h-3.5 w-3.5" />
          Draft Academic Privacy Notice
        </div>
        <h1 className="text-3xl font-bold text-slate-900">Privacy &amp; Data Protection Notice</h1>
        <p className="text-xs text-slate-500">
          Note: This notice describes the technical data-protection controls of the CertiChain academic major project
          and does not constitute formal legal or regulatory certification (such as GDPR/DPDP legal counsel sign-off).
        </p>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3 text-sm leading-relaxed text-slate-700">
        <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
          <Lock className="h-4 w-4 text-indigo-600" />
          1. Off-Chain Storage &amp; Masked Public Disclosure
        </h2>
        <p>
          Full student names, email addresses, registration numbers, academic transcripts, institutional onboarding
          documents, internal revocation explanations, and full certificate PDFs are stored strictly off-chain inside
          PostgreSQL and private server storage. Public and employer verification pages display masked student initials by
          default alongside institution name, degree title, issuance timestamp, and verification state.
        </p>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3 text-sm leading-relaxed text-slate-700">
        <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
          <Database className="h-4 w-4 text-indigo-600" />
          2. Blockchain Immutability &amp; Correction / Deletion Implications
        </h2>
        <p>
          CertificateRegistry smart contracts store only an opaque Keccak-256 certificate identifier, the exact PDF
          SHA-256 digest, the authorized institution wallet address, issuance timestamp, and a non-sensitive numeric
          revocation category code. No student personal information is written to the blockchain. Because Ethereum state
          and emitted logs are immutable and append-only, on-chain digests cannot be erased; factual errors or takedowns
          are handled through controlled certificate replacement (versioning), irreversible on-chain revocation, and
          role-governed off-chain record archival.
        </p>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-2 text-sm leading-relaxed text-slate-700">
        <h2 className="text-base font-bold text-slate-900">3. Access Control, Malware Scanning &amp; Logging</h2>
        <p>
          Cross-institution and cross-student access are denied at the API boundary. Uploaded documents undergo ClamAV
          scanning, and application logs automatically redact passwords, bearer JWT tokens, and private keys.
        </p>
      </section>
    </div>
  )
}
