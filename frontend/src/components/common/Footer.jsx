import { Link } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'

export default function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-slate-950 text-slate-300">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-4">
          <div className="md:col-span-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <span className="text-lg font-bold text-white">CertiChain</span>
                <p className="text-xs text-slate-400">One Platform. Every Certificate. Trusted Verification.</p>
              </div>
            </div>
            <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-400">
              A hybrid off-chain and Ethereum-compatible credential verification platform protecting academic integrity
              while keeping personal student data private and off-chain.
            </p>
            <p className="mt-3 text-xs text-slate-500">
              Platform Notice: CertiChain institutional approval verifies platform onboarding and authorized issuers;
              it does not independently replace government or statutory university accreditation.
            </p>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-200">Platform</h4>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li>
                <Link to="/verify" className="text-slate-400 hover:text-white">
                  Public Verification
                </Link>
              </li>
              <li>
                <Link to="/register-institution" className="text-slate-400 hover:text-white">
                  Institution Onboarding
                </Link>
              </li>
              <li>
                <Link to="/register" className="text-slate-400 hover:text-white">
                  Student &amp; Employer Sign Up
                </Link>
              </li>
              <li>
                <Link to="/login" className="text-slate-400 hover:text-white">
                  Portal Sign In
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-200">Role Portals</h4>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li>
                <Link to="/dashboard/admin" className="text-slate-400 hover:text-white">
                  Super Admin Trust Console
                </Link>
              </li>
              <li>
                <Link to="/dashboard/institution" className="text-slate-400 hover:text-white">
                  Institution Issuance Portal
                </Link>
              </li>
              <li>
                <Link to="/dashboard/student" className="text-slate-400 hover:text-white">
                  Student Credential Wallet
                </Link>
              </li>
              <li>
                <Link to="/dashboard/employer" className="text-slate-400 hover:text-white">
                  Employer Verification Suite
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-4 border-t border-slate-800 pt-6 text-xs text-slate-500 sm:flex-row">
          <p>&copy; {new Date().getFullYear()} CertiChain — B.Tech CSE Final-Year Major Project.</p>
          <div className="flex flex-wrap items-center gap-4">
            <Link to="/privacy" className="hover:text-white">
              Privacy Notice
            </Link>
            <Link to="/terms" className="hover:text-white">
              Terms &amp; Scope
            </Link>
            <span>SHA-256 Document Integrity &bull; RBAC &bull; Masked Public Disclosure</span>
          </div>
        </div>
      </div>
    </footer>
  )
}
