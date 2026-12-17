import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ShieldCheck,
  QrCode,
  Building2,
  FileCheck2,
  History,
  FileSpreadsheet,
  Lock,
  ArrowRight,
  CheckCircle2,
  Search,
  Layers,
  Ban,
} from 'lucide-react'
import { PREVIEW_CERTIFICATES } from '../data/previewFixtures'
import StatusBadge from '../components/common/StatusBadge'

const HOW_IT_WORKS = [
  {
    step: '01',
    title: 'Institutional Trust Onboarding',
    description:
      'Universities and colleges submit registration dossiers, supporting documents, and authorized representatives for Super Admin review.',
  },
  {
    step: '02',
    title: 'PDF + QR & SHA-256 Hashing',
    description:
      'Approved institutions generate tamper-evident PDF certificates embedded with unique verification QR codes and exact SHA-256 digests.',
  },
  {
    step: '03',
    title: 'On-Chain Hash Anchoring',
    description:
      'Only cryptographic hashes and issuer wallet signatures are anchored on the Ethereum-compatible smart contract—zero PII on-chain.',
  },
  {
    step: '04',
    title: 'Instant Public Verification',
    description:
      'Employers scan the QR code or enter a Certificate ID to verify authenticity, revocation status, and masked student details in seconds.',
  },
]

const FEATURES = [
  {
    icon: Building2,
    title: 'Institutional Trust Management',
    description:
      'Dedicated Super Admin review pipeline with Pending, Under Review, Approved, Rejected, and Suspended states.',
  },
  {
    icon: FileCheck2,
    title: 'Blockchain Certificate Issuance',
    description:
      'Solidity CertificateRegistry prevents duplicate IDs/hashes and restricts issuance strictly to authorized institution wallets.',
  },
  {
    icon: QrCode,
    title: 'QR & Document Hash Verification',
    description:
      'Detects altered PDFs (TAMPERED), revoked records (REVOKED), and distinguishes unregistered credentials fairly.',
  },
  {
    icon: History,
    title: 'Legacy Certificate Verification',
    description:
      'Students upload pre-CertiChain certificates for manual institutional review—never auto-authenticated by OCR alone.',
  },
  {
    icon: FileSpreadsheet,
    title: 'Bulk Excel Issuance',
    description:
      'Upload student spreadsheets with column mapping, duplicate detection, missing-field validation, and batch certificate generation.',
  },
  {
    icon: Ban,
    title: 'Revocation & Audit Governance',
    description:
      'Supports direct revocations, suspended-institution revocation requests, emergency admin intervention, and full audit logs.',
  },
]

export default function LandingPage() {
  const [demoCode, setDemoCode] = useState('CC-2026-MIT-8F3A91')
  const matchedDemo =
    PREVIEW_CERTIFICATES.find((c) => c.certificateCode.toUpperCase() === demoCode.trim().toUpperCase()) || null

  return (
    <div>
      {/* 2. Hero Section */}
      <section className="relative overflow-hidden border-b border-slate-200 bg-gradient-to-b from-indigo-50/70 via-white to-slate-50">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:px-8 lg:py-24">
          <div className="lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-indigo-700 shadow-xs">
              <ShieldCheck className="h-4 w-4" />
              Universal Academic &amp; Professional Credential Trust
            </div>

            <h1 className="mt-5 text-4xl font-extrabold tracking-tight text-slate-900 sm:text-5xl lg:text-6xl">
              One Platform. Every Certificate.{' '}
              <span className="text-indigo-600">Trusted Verification.</span>
            </h1>

            <p className="mt-5 max-w-2xl text-lg leading-relaxed text-slate-600">
              CertiChain empowers approved educational institutions to issue tamper-proof digital credentials anchored on
              Ethereum-compatible smart contracts, while enabling instant QR verification and institutional review of
              legacy certificates.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                to="/verify"
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
              >
                <QrCode className="h-4 w-4" />
                Verify a Certificate
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/register-institution"
                className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3.5 text-sm font-semibold text-slate-800 shadow-xs transition hover:bg-slate-50"
              >
                <Building2 className="h-4 w-4 text-indigo-600" />
                Register Institution
              </Link>
            </div>

            <div className="mt-8 grid max-w-xl grid-cols-3 gap-4 border-t border-slate-200 pt-6">
              <div>
                <p className="text-xs font-medium text-slate-500">On-Chain Privacy</p>
                <p className="mt-1 text-sm font-bold text-slate-900">Zero Student PII</p>
              </div>
              <div>
                <p className="text-xs font-medium text-slate-500">Public Disclosure</p>
                <p className="mt-1 text-sm font-bold text-slate-900">Masked by Default</p>
              </div>
              <div>
                <p className="text-xs font-medium text-slate-500">Legacy Support</p>
                <p className="mt-1 text-sm font-bold text-slate-900">Human-Verified</p>
              </div>
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-200/60">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4">
                <div>
                  <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
                    Verification Snapshot
                  </span>
                  <h2 className="text-base font-bold text-slate-900">Public Masked Output</h2>
                </div>
                <StatusBadge status="VERIFIED" />
              </div>

              <div className="mt-4 space-y-3 text-sm">
                <div className="flex justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                  <span className="text-slate-500">Certificate ID</span>
                  <span className="font-mono font-semibold text-slate-900">CC-2026-MIT-8F3A91</span>
                </div>
                <div className="flex justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                  <span className="text-slate-500">Holder (Masked)</span>
                  <span className="font-semibold text-slate-900">A***** S*****</span>
                </div>
                <div className="flex justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                  <span className="text-slate-500">Credential</span>
                  <span className="font-semibold text-slate-900">B.Tech CSE</span>
                </div>
                <div className="flex justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                  <span className="text-slate-500">Issuer</span>
                  <span className="font-semibold text-slate-900">Metropolitan Inst. of Tech</span>
                </div>
                <div className="flex justify-between rounded-xl bg-slate-50 px-3.5 py-2.5">
                  <span className="text-slate-500">Origin</span>
                  <StatusBadge status="BLOCKCHAIN_ISSUED" />
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between rounded-xl bg-indigo-50 px-4 py-3 text-xs text-indigo-900">
                <span>Sample preview record (Phase 2 UI)</span>
                <Link to="/verify/CC-2026-MIT-8F3A91" className="font-semibold underline">
                  Inspect Live UI &rarr;
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 3. Project Introduction */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="grid gap-10 rounded-3xl border border-slate-200 bg-white p-8 shadow-xs lg:grid-cols-2 lg:p-12">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              The Verification Challenge
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
              Why Traditional Credential Checks Fail Employers &amp; Universities
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-slate-600">
              Every year, institutions issue thousands of degree, internship, and training certificates. Employers face
              slow manual email/postal verification, forged PDFs, and inconsistent registrar processes across different
              colleges.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            {[
              ['Tamper Detection', 'Any single-byte PDF edit changes its SHA-256 hash and fails verification immediately.'],
              ['Unified Portal', 'One centralized verification portal across multiple onboarded educational institutions.'],
              ['Legacy Coverage', 'Pre-CertiChain graduates can request institutional review without starting from scratch.'],
              ['Fair Classification', 'Unregistered documents are never blindly flagged as fake—clear explanations guide verifiers.'],
            ].map(([title, desc]) => (
              <div key={title} className="rounded-2xl bg-slate-50 p-4">
                <h3 className="text-sm font-bold text-slate-900">{title}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 4. How CertiChain Works */}
      <section id="how-it-works" className="border-y border-slate-200 bg-white py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">Architecture Flow</span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">How CertiChain Works</h2>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {HOW_IT_WORKS.map((item) => (
              <div key={item.step} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-6">
                <span className="font-mono text-xs font-bold text-indigo-600">STEP {item.step}</span>
                <h3 className="mt-2 text-base font-bold text-slate-900">{item.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.description}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* 5. Main Features */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">Platform Capabilities</span>
          <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            Built for Governance, Scale, and Auditability
          </h2>
        </div>

        <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feat) => {
            const Icon = feat.icon
            return (
              <div key={feat.title} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-base font-bold text-slate-900">{feat.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{feat.description}</p>
              </div>
            )
          })}
        </div>
      </section>

      {/* 6. Certificate Verification Demonstration */}
      <section className="border-y border-slate-200 bg-slate-900 py-16 text-white">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid gap-10 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-5">
              <span className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
                Interactive UI Demonstration
              </span>
              <h2 className="mt-2 text-3xl font-bold">Test the Verification Experience</h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-300">
                Try switching between sample Certificate IDs from our Phase 2 UI fixtures to preview how CertiChain
                displays Verified, Revoked, Legacy, Suspended-Issuer, and Unregistered states with masked student names.
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                {PREVIEW_CERTIFICATES.map((cert) => (
                  <button
                    key={cert.id}
                    type="button"
                    onClick={() => setDemoCode(cert.certificateCode)}
                    className={`rounded-lg px-2.5 py-1.5 font-mono text-xs transition ${
                      demoCode === cert.certificateCode
                        ? 'bg-indigo-500 text-white'
                        : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                    }`}
                  >
                    {cert.certificateCode}
                  </button>
                ))}
              </div>
            </div>

            <div className="lg:col-span-7">
              <div className="rounded-2xl border border-slate-700 bg-slate-800/90 p-6">
                <div className="flex flex-col gap-3 sm:flex-row">
                  <div className="relative flex-1">
                    <Search className="absolute top-3 left-3.5 h-4 w-4 text-slate-400" />
                    <input
                      type="text"
                      value={demoCode}
                      onChange={(e) => setDemoCode(e.target.value)}
                      placeholder="Enter Certificate ID (e.g. CC-2026-MIT-8F3A91)"
                      className="w-full rounded-xl border border-slate-600 bg-slate-900 py-2.5 pr-4 pl-10 font-mono text-sm text-white outline-none focus:border-indigo-400"
                    />
                  </div>
                  <Link
                    to={`/verify/${encodeURIComponent(demoCode.trim() || 'CC-2026-MIT-8F3A91')}`}
                    className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500"
                  >
                    Open Full Verifier
                    <ArrowRight className="h-4 w-4" />
                  </Link>
                </div>

                {matchedDemo ? (
                  <div className="mt-5 rounded-xl border border-slate-700 bg-slate-900/90 p-4 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-indigo-300">{matchedDemo.certificateCode}</span>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={matchedDemo.verificationStatus} />
                        <StatusBadge status={matchedDemo.credentialOrigin} />
                      </div>
                    </div>
                    <div className="mt-3 grid gap-2 text-xs text-slate-300 sm:grid-cols-2">
                      <p>
                        <span className="text-slate-400">Masked Student:</span> {matchedDemo.maskedStudentName}
                      </p>
                      <p>
                        <span className="text-slate-400">Course:</span> {matchedDemo.degreeOrCourse}
                      </p>
                      <p>
                        <span className="text-slate-400">Institution:</span> {matchedDemo.institutionName}
                      </p>
                      <p>
                        <span className="text-slate-400">Issue Date:</span> {matchedDemo.issueDate}
                      </p>
                    </div>
                  </div>
                ) : (
                  <div className="mt-5 rounded-xl border border-slate-700 bg-slate-900/90 p-4 text-xs text-slate-300">
                    <strong className="text-white">UNREGISTERED:</strong> No sample preview record matched{' '}
                    <span className="font-mono">{demoCode}</span>. Unregistered credentials are not automatically
                    labeled as fake.
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 7. Institutional Registration Section */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="grid gap-10 rounded-3xl border border-indigo-100 bg-indigo-50/60 p-8 lg:grid-cols-12 lg:items-center lg:p-12">
          <div className="lg:col-span-8">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-700">
              Institutional Trust Onboarding
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
              Ready to Issue Verifiable Credentials for Your Institution?
            </h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-600">
              Register your institution, upload charter/authorization documents, nominate authorized representatives,
              and receive blockchain issuance permissions upon Super Admin verification.
            </p>
            <ul className="mt-5 grid gap-2.5 text-sm text-slate-700 sm:grid-cols-2">
              {[
                'Strict Super Admin approval gate before issuance',
                'Separate platform trust vs. government accreditation',
                'Suspended institutions retain revocation-request rights',
                'Previously issued certificates stay valid on suspension',
              ].map((point) => (
                <li key={point} className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-indigo-600" />
                  <span>{point}</span>
                </li>
              ))}
            </ul>
          </div>
          <div className="flex flex-col gap-3 lg:col-span-4">
            <Link
              to="/register-institution"
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700"
            >
              Start Institution Application
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/dashboard/admin"
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Preview Trust Console
            </Link>
          </div>
        </div>
      </section>

      {/* 8. Security Explanation */}
      <section id="security" className="border-t border-slate-200 bg-white py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              Defense-in-Depth Architecture
            </span>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
              Privacy-Preserving Security by Design
            </h2>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 p-6">
              <Lock className="h-6 w-6 text-indigo-600" />
              <h3 className="mt-4 text-base font-bold text-slate-900">Off-Chain PII, On-Chain Proofs</h3>
              <p className="mt-2 text-sm text-slate-600">
                Student names, registration numbers, and PDFs live securely in PostgreSQL &amp; private storage. Only
                cryptographic SHA-256 hashes and issuer signatures touch the blockchain.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 p-6">
              <Layers className="h-6 w-6 text-indigo-600" />
              <h3 className="mt-4 text-base font-bold text-slate-900">Masked Public Disclosure</h3>
              <p className="mt-2 text-sm text-slate-600">
                Public QR and ID lookups display masked student names and credential status only. Full identity access
                requires authorized consent workflows.
              </p>
            </div>
            <div className="rounded-2xl border border-slate-200 p-6">
              <ShieldCheck className="h-6 w-6 text-indigo-600" />
              <h3 className="mt-4 text-base font-bold text-slate-900">Backend RBAC &amp; Audit Trails</h3>
              <p className="mt-2 text-sm text-slate-600">
                FastAPI enforces JWT + role + institution-status checks on every endpoint with strict tenant isolation
                and immutable audit logging.
              </p>
            </div>
          </div>
        </div>
      </section>
    </div>
  )
}
