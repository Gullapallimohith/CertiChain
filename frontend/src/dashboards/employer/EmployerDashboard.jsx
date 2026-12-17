import { useCallback, useEffect, useState } from 'react'
import { Search, History, Lock, QrCode, FileCheck2, Upload, FileText } from 'lucide-react'
import DashboardLayout from '../../layouts/DashboardLayout'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import EmptyState from '../../components/common/EmptyState'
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
    onChainAnchored: Boolean(data.on_chain_anchored),
    blockchainRegisteredAt: data.blockchain_registered_at,
    txHash: data.tx_hash,
    blockNumber: data.block_number,
    networkName: data.network_name,
    chainId: data.chain_id,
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
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')

  const loadHistory = useCallback(async () => {
    if (!isAuthenticated || (user?.role !== 'EMPLOYER' && user?.role !== 'SUPER_ADMIN')) return
    try {
      const { data } = await api.get('/verifications/employer/history')
      setHistoryRows(data || [])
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
    { id: 'history', label: 'Verification History', icon: History, badge: historyRows.length },
    { id: 'legacy', label: 'Legacy Certs (Phase 8)', icon: Lock },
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
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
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
      )}

      {activeTab === 'legacy' && (
        <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-6 space-y-2 text-xs text-amber-950">
          <h2 className="text-sm font-bold">Legacy Certificate Verification Workflows (Phase 8 Feature)</h2>
          <p>
            Institution-validated verification for credentials issued prior to joining CertiChain arrives in Phase 8.
            OCR alone never auto-authenticates legacy PDFs.
          </p>
        </div>
      )}
    </DashboardLayout>
  )
}
