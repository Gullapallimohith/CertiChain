import { FileCheck2, Building2 } from 'lucide-react'

export default function TermsPage() {
  return (
    <div className="mx-auto max-w-4xl px-4 py-12 sm:px-6 space-y-8">
      <div className="space-y-2">
        <div className="inline-flex items-center gap-2 rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-800">
          <FileCheck2 className="h-3.5 w-3.5" />
          Draft Platform Terms &amp; Trust Disclosures
        </div>
        <h1 className="text-3xl font-bold text-slate-900">Platform Terms &amp; Verification Scope</h1>
        <p className="text-xs text-slate-500">
          Draft demonstration governance terms for the CertiChain platform (not formal legal advice).
        </p>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3 text-sm leading-relaxed text-slate-700">
        <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
          <Building2 className="h-4 w-4 text-indigo-600" />
          1. Platform Authorization vs. Government Accreditation
        </h2>
        <p>
          Super Admin approval and blockchain wallet authorization confirm that an educational institution completed
          CertiChain onboarding review. Platform onboarding does <strong>not</strong> independently prove or substitute
          for statutory, national, or government university accreditation.
        </p>
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3 text-sm leading-relaxed text-slate-700">
        <h2 className="text-base font-bold text-slate-900">2. Unregistered Credentials &amp; Institutional Suspension</h2>
        <p>
          An unregistered certificate lookup means the credential has not been registered on CertiChain; it must not be
          automatically interpreted as fraudulent. Suspending an institution disables new certificate issuance while
          preserving previously anchored historical records unless explicitly revoked through governance workflows.
        </p>
      </section>
    </div>
  )
}
