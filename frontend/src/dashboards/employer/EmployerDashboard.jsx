import { useCallback, useEffect, useState } from 'react'
import { Search, History, Lock, QrCode, FileCheck2, Upload, FileText, BarChart3, KeyRound } from 'lucide-react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import DashboardLayout from '../../layouts/DashboardLayout'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import EmptyState from '../../components/common/EmptyState'
import AccountSecurityPanel from '../../components/common/AccountSecurityPanel'
import VerificationResultCard from '../../components/verification/VerificationResultCard'
import api from '../../services/api'
import { useAuth } from '../../context/AuthContext'

function mapResult(data) {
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
    isRevoked: Boolean(data.is_revoked),
    revokedAt: data.revoked_at,
    revocationReasonCategory: data.revocation_reason_category,
    revocationTxHash: data.revocation_tx_hash,
    isSuperseded: Boolean(data.is_superseded),
    supersededByCode: data.superseded_by_code,
    verifiedAt: data.verified_at,
  }
}

export default function EmployerDashboard() {
  const { user, isAuthenticated } = useAuth()
  const [activeTab, setActiveTab] = useState('verify')
  const [certCode, setCertCode] = useState('')
  const [pdfFile, setPdfFile] = useState(null)
  const [result, setResult] = useState(null)
  const [historyRows, setHistoryRows] = useState([])
  const [empAnalytics, setEmpAnalytics] = useState(null)
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  const loadHistory = useCallback(async () => {
    if (!isAuthenticated || (user?.role !== 'EMPLOYER' && user?.role !== 'SUPER_ADMIN')) return
    try {
      const [histRes, anaRes] = await Promise.all([
        api.get('/verifications/employer/history'),
        api.get('/analytics/employer').catch(() => ({ data: null })),
      ])
      setHistoryRows(histRes.data || [])
      setEmpAnalytics(anaRes.data)
    } catch {
      // Non-employer or public view keeps history empty
    }
  }, [isAuthenticated, user?.role])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  const navItems = [
    { id: 'verify', label: 'Verify Certificate', icon: Search },
    { id: 'pdf', label: 'PDF Integrity Check', icon: Upload },
    { id: 'history', label: 'Verification Analytics & History', icon: BarChart3, badge: historyRows.length },
    { id: 'legacy', label: 'Legacy Guide', icon: Lock },
    ...(isAuthenticated ? [{ id: 'security', label: 'Security & MFA', icon: KeyRound }] : []),
  ]

  const handleLookup = async (e) => {
    e.preventDefault()
    if (!certCode.trim()) return
    setErrorMsg('')
    setLoading(true)
    try {
      const { data } = await api.get(`/verifications/public/${encodeURIComponent(certCode.trim())}`)
      setResult(mapResult(data))
      await loadHistory()
    } catch (err) {
      setErrorMsg(err.message || 'Verification lookup failed.')
    } finally {
      setLoading(false)
    }
  }

  const handlePdfUploadVerify = async (e) => {
    e.preventDefault()
    if (!pdfFile) return
    setErrorMsg('')
    setLoading(true)
    try {
      const formData = new FormData()
      formData.append('file', pdfFile)
      if (certCode.trim()) formData.append('certificate_code', certCode.trim())
      const { data } = await api.post('/verifications/public/verify-pdf', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setResult(mapResult(data))
      await loadHistory()
    } catch (err) {
      setErrorMsg(err.message || 'PDF verification failed.')
    } finally {
      setLoading(false)
    }
  }

  const confirmedMatches = historyRows.filter(
    (r) =>
      r.result_status === 'BLOCKCHAIN_REGISTRATION_CONFIRMED' || r.result_status === 'DOCUMENT_INTEGRITY_VERIFIED',
  ).length

  return (
    <DashboardLayout
      roleTitle="Employer / Verifier"
      roleSubtitle={`${user?.fullName || 'Public Verifier'} • Live Blockchain Credential Verification`}
      navItems={navItems}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {errorMsg && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">{errorMsg}</div>
      )}

      {(activeTab === 'verify' || activeTab === 'pdf') && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard title="Checks Recorded" value={historyRows.length} icon={FileCheck2} accent="indigo" />
            <StatCard title="Blockchain Confirmed" value={confirmedMatches} icon={QrCode} accent="emerald" />
            <StatCard title="Privacy Policy" value="Masked PII" subtitle="Zero gas • Read-only RPC" icon={Lock} accent="sky" />
          </div>

          {activeTab === 'verify' ? (
            <form
              onSubmit={handleLookup}
              className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs sm:flex-row"
            >
              <div className="relative flex-1">
                <Search className="absolute top-3 left-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  value={certCode}
                  onChange={(e) => setCertCode(e.target.value)}
                  placeholder="Enter Certificate ID (e.g. CC-2026-...)"
                  className="w-full rounded-xl border border-slate-300 py-2.5 pr-4 pl-10 font-mono text-sm outline-none focus:border-indigo-500"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                {loading ? 'Verifying...' : 'Verify Credential'}
              </button>
            </form>
          ) : (
            <form onSubmit={handlePdfUploadVerify} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
              <input
                type="text"
                value={certCode}
                onChange={(e) => setCertCode(e.target.value)}
                placeholder="Optional Certificate ID (recommended when testing modified PDFs)"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 font-mono text-sm"
              />
              <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-6 text-center hover:border-indigo-400">
                <FileText className="h-7 w-7 text-indigo-600" />
                <span className="mt-2 text-xs font-semibold text-slate-800">
                  {pdfFile ? pdfFile.name : 'Choose PDF certificate to verify SHA-256 against smart contract'}
                </span>
                <input
                  type="file"
                  accept=".pdf,application/pdf"
                  className="hidden"
                  onChange={(e) => setPdfFile(e.target.files?.[0] || null)}
                />
              </label>
              <button
                type="submit"
                disabled={loading || !pdfFile}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {loading ? 'Hashing & Checking...' : 'Verify Uploaded PDF'}
              </button>
            </form>
          )}

          <VerificationResultCard
            result={result}
            onSwitchToPdfUpload={() => setActiveTab('pdf')}
          />
        </div>
      )}

      {activeTab === 'history' && (
        <div className="space-y-6">
          {empAnalytics?.kpis && (
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <StatCard title="Total Attempts" value={empAnalytics.kpis.total_verification_attempts} icon={Search} accent="indigo" />
              <StatCard title="PDF Integrity OK" value={empAnalytics.kpis.document_integrity_verified} icon={FileCheck2} accent="emerald" />
              <StatCard title="Chain Confirmed" value={empAnalytics.kpis.blockchain_registration_confirmed} icon={QrCode} accent="sky" />
              <StatCard title="Hash Mismatches" value={empAnalytics.kpis.hash_mismatches} icon={Upload} accent="rose" />
              <StatCard title="Revoked Results" value={empAnalytics.kpis.revoked_results} icon={Lock} accent="amber" />
            </div>
          )}

          {empAnalytics?.by_status?.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <h3 className="text-sm font-bold text-slate-900 mb-3">Verification Result Breakdown</h3>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={empAnalytics.by_status}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="status" tick={{ fontSize: 10 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" fill="#4f46e5" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
            <div className="border-b border-slate-100 px-5 py-4">
              <h2 className="text-sm font-bold text-slate-900">Your Private Employer Verification History</h2>
              <p className="text-xs text-slate-500">
                Public PDF uploads are never persisted. Only your own verification audit summaries appear here.
              </p>
            </div>
          {historyRows.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={History}
                title="No Verification History Recorded"
                description={
                  isAuthenticated
                    ? 'Verified lookups performed while signed in appear here.'
                    : 'Sign in with an Employer account to persist verification audit history.'
                }
              />
            </div>
          ) : (
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Certificate ID</th>
                  <th className="px-5 py-3.5">Masked Name</th>
                  <th className="px-5 py-3.5">Institution</th>
                  <th className="px-5 py-3.5">Method</th>
                  <th className="px-5 py-3.5">Result</th>
                  <th className="px-5 py-3.5">Checked At</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {historyRows.map((row) => (
                  <tr key={row.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3.5 font-mono font-semibold text-indigo-700">{row.certificate_code}</td>
                    <td className="px-5 py-3.5">{row.masked_student_name || '—'}</td>
                    <td className="px-5 py-3.5 text-slate-700">{row.institution_name || '—'}</td>
                    <td className="px-5 py-3.5">{row.verification_method}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={row.result_status} />
                    </td>
                    <td className="px-5 py-3.5 text-slate-500">{new Date(row.created_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          </div>
        </div>
      )}

      {activeTab === 'legacy' && (
        <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-6 space-y-3 text-xs text-sky-950">
          <h2 className="text-sm font-bold">How Legacy Pre-CertiChain Verification Works</h2>
          <p>
            Employers can verify legacy certificates directly in the <strong>Verify Certificate</strong> tab (using a{' '}
            <code className="rounded bg-white px-1.5 py-0.5 font-mono">LEG-...</code> verification ID or QR link) or upload
            the original unmodified PDF under <strong>PDF Integrity Check</strong>.
          </p>
          <ul className="list-disc pl-5 space-y-1">
            <li>
              <strong>Pending / Rejected Requests:</strong> Clearly labeled as unverified — never presented as blockchain
              verified.
            </li>
            <li>
              <strong>Institution-Verified (Chain Pending):</strong> Validated by the issuing institution against historical
              student records, awaiting on-chain anchoring.
            </li>
            <li>
              <strong>Blockchain Registration Confirmed:</strong> Original unmodified PDF SHA-256 hash anchored on{' '}
              <code className="font-mono">CertificateRegistry</code> without altering the student&apos;s document.
            </li>
          </ul>
        </div>
      )}

      {activeTab === 'security' && isAuthenticated && <AccountSecurityPanel />}
    </DashboardLayout>
  )
}
