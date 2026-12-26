import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  Search,
  History,
  Lock,
  QrCode,
  FileCheck2,
  Upload,
  FileText,
  BarChart3,
  KeyRound,
  ImagePlus,
  Receipt,
  Download,
  ExternalLink,
} from 'lucide-react'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import DashboardLayout from '../../layouts/DashboardLayout'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import EmptyState from '../../components/common/EmptyState'
import AccountSecurityPanel from '../../components/common/AccountSecurityPanel'
import LanguagePreferencesCard from '../../components/common/LanguagePreferencesCard'
import VerificationResultCard from '../../components/verification/VerificationResultCard'
import VerificationProgressStepper from '../../components/verification/VerificationProgressStepper'
import QrScannerPanel, { QrImageUploadBox } from '../../components/verification/QrScannerPanel'
import api from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import { formatUtcTimestamp, normalizeVerifyPayload } from '../../utils/verifyMapping'
import { normalizeLanguageCode } from '../../i18n/languages'

const VERIFY_TABS = ['verify', 'scan', 'qr-image', 'pdf']

export default function EmployerDashboard() {
  const { t, i18n } = useTranslation(['dashboards', 'verify', 'common'])
  const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const { user, isAuthenticated } = useAuth()
  const { resolvedTheme } = useTheme()
  const isDark = resolvedTheme === 'dark'
  const gridColor = isDark ? '#334155' : '#e2e8f0'
  const tickStyle = { fontSize: 10, fill: isDark ? '#cbd5e1' : '#475569' }
  const tooltipStyle = {
    backgroundColor: isDark ? '#1e293b' : '#ffffff',
    borderColor: isDark ? '#475569' : '#cbd5e1',
    color: isDark ? '#f8fafc' : '#0f172a',
    borderRadius: '0.75rem',
    fontSize: '12px',
  }
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const [activeTab, setActiveTab] = useState(() => searchParams.get('tab') || 'verify')
  const [certCode, setCertCode] = useState('')
  const [pdfFile, setPdfFile] = useState(null)
  const [result, setResult] = useState(null)
  const [historyRows, setHistoryRows] = useState([])
  const [myReceipts, setMyReceipts] = useState([])
  const [empAnalytics, setEmpAnalytics] = useState(null)
  const [historySearch, setHistorySearch] = useState('')
  const [historyStatusFilter, setHistoryStatusFilter] = useState('')
  const [historyMethodFilter, setHistoryMethodFilter] = useState('')
  const [receiptSearch, setReceiptSearch] = useState('')
  const [loading, setLoading] = useState(false)
  const [errorMsg, setErrorMsg] = useState('')
  const [downloadingReceiptCode, setDownloadingReceiptCode] = useState('')

  const canUseEmployerHistory =
    isAuthenticated && (user?.role === 'EMPLOYER' || user?.role === 'SUPER_ADMIN')

  const loadHistory = useCallback(async () => {
    if (!isAuthenticated) return
    try {
      const promises = [
        api
          .get('/verifications/receipts/my', {
            params: {
              ...(receiptSearch.trim() ? { q: receiptSearch.trim() } : {}),
            },
          })
          .catch(() => ({ data: [] })),
      ]

      if (canUseEmployerHistory) {
        promises.push(
          api.get('/verifications/employer/history', {
            params: {
              ...(historySearch.trim() ? { q: historySearch.trim() } : {}),
              ...(historyStatusFilter ? { status_filter: historyStatusFilter } : {}),
              ...(historyMethodFilter ? { method: historyMethodFilter } : {}),
            },
          }),
        )
        promises.push(api.get('/analytics/employer').catch(() => ({ data: null })))
      }

      const [rcpRes, histRes, anaRes] = await Promise.all(promises)
      setMyReceipts(rcpRes?.data || [])
      if (histRes) setHistoryRows(histRes.data || [])
      if (anaRes) setEmpAnalytics(anaRes.data)
    } catch {
      // Public or unauthorized roles keep private history empty
    }
  }, [
    canUseEmployerHistory,
    historyMethodFilter,
    historySearch,
    historyStatusFilter,
    isAuthenticated,
    receiptSearch,
  ])

  useEffect(() => {
    loadHistory()
  }, [loadHistory])

  const navItems = [
    { id: 'verify', label: t('verify:page.tabs.id'), icon: Search },
    { id: 'scan', label: t('verify:page.tabs.camera'), icon: QrCode },
    { id: 'qr-image', label: t('verify:page.tabs.qrImage'), icon: ImagePlus },
    { id: 'pdf', label: t('verify:page.tabs.pdf'), icon: Upload },
    { id: 'history', label: t('dashboards:employer.nav.history'), icon: BarChart3, badge: historyRows.length },
    ...(isAuthenticated
      ? [{ id: 'receipts', label: t('dashboards:employer.nav.receipts'), icon: Receipt, badge: myReceipts.length }]
      : []),
    { id: 'security', label: t('dashboards:employer.nav.preferences'), icon: KeyRound },
    { id: 'legacy', label: 'Legacy Guide', icon: Lock },
  ]

  const runLookup = useCallback(
    async (codeToVerify, method = 'ID_LOOKUP') => {
      const clean = (codeToVerify || '').trim()
      if (!clean) return
      setErrorMsg('')
      setLoading(true)
      try {
        const { data } = await api.get(`/verifications/public/${encodeURIComponent(clean)}`, {
          params: { method, lang: activeLang },
        })
        setCertCode(clean)
        setResult(normalizeVerifyPayload(data))
        await loadHistory()
      } catch (err) {
        setErrorMsg(err.message || t('verify:page.networkError'))
      } finally {
        setLoading(false)
      }
    },
    [activeLang, loadHistory, t],
  )

  const handleLookup = async (e) => {
    e.preventDefault()
    await runLookup(certCode, 'ID_LOOKUP')
  }

  const handleQrResolved = useCallback(
    (parsed, method) => {
      setErrorMsg('')
      if (!parsed?.valid || !parsed.code) return
      if (parsed.kind === 'receipt') {
        navigate(`/receipts/${encodeURIComponent(parsed.code)}`)
        return
      }
      runLookup(parsed.code, method || 'QR_SCAN')
    },
    [navigate, runLookup],
  )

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
      setResult(normalizeVerifyPayload(data))
      await loadHistory()
    } catch (err) {
      setErrorMsg(err.message || 'PDF verification failed.')
    } finally {
      setLoading(false)
    }
  }

  const downloadReceiptPdf = async (receiptCode) => {
    setDownloadingReceiptCode(receiptCode)
    setErrorMsg('')
    try {
      const res = await api.get(`/verifications/public/receipts/${encodeURIComponent(receiptCode)}/pdf`, {
        params: {
          lang: activeLang,
          mode: activeLang === 'en' ? 'english' : 'bilingual',
        },
        responseType: 'blob',
      })
      const blobUrl = URL.createObjectURL(new Blob([res.data], { type: 'application/pdf' }))
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = `CertiChain_Receipt_${receiptCode}_${activeLang}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 5000)
      await loadHistory()
    } catch (err) {
      setErrorMsg(err.message || 'Unable to download receipt PDF.')
    } finally {
      setDownloadingReceiptCode('')
    }
  }

  const generateReceiptFromHistoryRow = async (row) => {
    setDownloadingReceiptCode(row.id)
    setErrorMsg('')
    try {
      const { data } = await api.post('/verifications/public/receipts', {
        certificate_code: row.certificate_code,
        verification_method: row.verification_method || 'ID_LOOKUP',
      })
      await downloadReceiptPdf(data.receipt_code)
    } catch (err) {
      setErrorMsg(err.message || 'Unable to issue receipt from history row.')
      setDownloadingReceiptCode('')
    }
  }

  const confirmedMatches = historyRows.filter(
    (r) =>
      r.result_status === 'BLOCKCHAIN_REGISTRATION_CONFIRMED' || r.result_status === 'DOCUMENT_INTEGRITY_VERIFIED',
  ).length

  return (
    <DashboardLayout
      roleTitle={t('dashboards:shell.roleLabels.employer')}
      roleSubtitle={`${user?.fullName || t('common:roles.PUBLIC_VERIFIER')} • ${t('dashboards:employer.headerTitle')}`}
      navItems={navItems}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {errorMsg && (
        <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          {errorMsg}
        </div>
      )}

      {VERIFY_TABS.includes(activeTab) && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard title={t('dashboards:employer.historyTitle')} value={historyRows.length} icon={FileCheck2} accent="indigo" />
            <StatCard title={t('verify:result.statuses.BLOCKCHAIN_REGISTRATION_CONFIRMED.heading')} value={confirmedMatches} icon={QrCode} accent="emerald" />
            <StatCard title={t('common:roles.EMPLOYER')} value={t('dashboards:employer.receiptsTitle')} subtitle={t('dashboards:employer.maskedNotice')} icon={Lock} accent="sky" />
          </div>

          {activeTab === 'verify' && (
            <form
              onSubmit={handleLookup}
              className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs sm:flex-row"
            >
              <div className="relative flex-1">
                <Search className="absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
                <input
                  type="text"
                  aria-label="Certificate ID"
                  value={certCode}
                  onChange={(e) => setCertCode(e.target.value)}
                  placeholder={t('verify:page.idPlaceholder')}
                  className="w-full rounded-xl border border-slate-300 py-2.5 pe-4 ps-10 font-mono text-sm outline-none focus:border-indigo-500"
                />
              </div>
              <button
                type="submit"
                disabled={loading}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                {loading ? t('verify:page.verifyingBtn') : t('verify:page.verifyBtn')}
              </button>
            </form>
          )}

          {activeTab === 'scan' && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <QrScannerPanel
                active={activeTab === 'scan'}
                onQrResolved={handleQrResolved}
                onFallbackToId={() => setActiveTab('verify')}
                onFallbackToImage={() => setActiveTab('qr-image')}
              />
            </div>
          )}

          {activeTab === 'qr-image' && (
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
              <QrImageUploadBox
                onQrResolved={handleQrResolved}
                onError={(msg) => setErrorMsg(msg)}
              />
            </div>
          )}

          {activeTab === 'pdf' && (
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

          <VerificationProgressStepper loading={loading} steps={result?.verificationSteps || []} />

          <VerificationResultCard
            result={result}
            onSwitchToPdfUpload={() => setActiveTab('pdf')}
            onReset={() => setResult(null)}
            onReceiptGenerated={() => loadHistory()}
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
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.employerBreakdown')}</h3>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={empAnalytics.by_status}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                    <XAxis dataKey="status" tick={tickStyle} stroke={gridColor} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: isDark ? '#cbd5e1' : '#475569' }} stroke={gridColor} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="count" fill="#6366f1" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
            <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-sm font-bold text-slate-900">{t('panels.employerHistoryBox')}</h2>
                <p className="text-xs text-slate-500">
                  Public PDF uploads are never persisted. Only your own verification audit summaries appear here.
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="text"
                  aria-label="Search verification history"
                  value={historySearch}
                  onChange={(e) => setHistorySearch(e.target.value)}
                  placeholder="Search ID, institution..."
                  className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
                />
                <select
                  aria-label="Filter by method"
                  value={historyMethodFilter}
                  onChange={(e) => setHistoryMethodFilter(e.target.value)}
                  className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs outline-none focus:border-indigo-500"
                >
                  <option value="">All Methods</option>
                  <option value="ID_LOOKUP">Certificate ID</option>
                  <option value="QR_SCAN">Live QR Scan</option>
                  <option value="QR_IMAGE">QR Image</option>
                  <option value="PDF_UPLOAD">PDF Upload</option>
                </select>
                <select
                  aria-label="Filter by status"
                  value={historyStatusFilter}
                  onChange={(e) => setHistoryStatusFilter(e.target.value)}
                  className="rounded-xl border border-slate-300 px-2.5 py-1.5 text-xs outline-none focus:border-indigo-500"
                >
                  <option value="">All Results</option>
                  <option value="DOCUMENT_INTEGRITY_VERIFIED">PDF Verified</option>
                  <option value="BLOCKCHAIN_REGISTRATION_CONFIRMED">Chain Confirmed</option>
                  <option value="DOCUMENT_HASH_MISMATCH">Tampered / Mismatch</option>
                  <option value="CERTIFICATE_REVOKED">Revoked</option>
                  <option value="CERTIFICATE_NOT_FOUND">Not Found</option>
                </select>
              </div>
            </div>
            {historyRows.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={History}
                  title="No Verification History Recorded"
                  description={
                    isAuthenticated
                      ? 'Verified lookups matching your current filters appear here.'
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
                    <th className="px-5 py-3.5">Receipt</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {historyRows.map((row) => (
                    <tr key={row.id} className="hover:bg-slate-50">
                      <td className="px-5 py-3.5 font-mono font-semibold text-indigo-700">{row.certificate_code}</td>
                      <td className="px-5 py-3.5">{row.masked_student_name || '—'}</td>
                      <td className="px-5 py-3.5 text-slate-700">{row.institution_name || '—'}</td>
                      <td className="px-5 py-3.5">
                        <StatusBadge status={row.verification_method} />
                      </td>
                      <td className="px-5 py-3.5">
                        <StatusBadge status={row.result_status} />
                      </td>
                      <td className="px-5 py-3.5 text-slate-500">{formatUtcTimestamp(row.created_at)}</td>
                      <td className="px-5 py-3.5">
                        {row.receipt_code ? (
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => downloadReceiptPdf(row.receipt_code)}
                              disabled={downloadingReceiptCode === row.receipt_code}
                              className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800"
                            >
                              <Download className="h-3 w-3" />
                              PDF
                            </button>
                            <Link
                              to={`/receipts/${encodeURIComponent(row.receipt_code)}`}
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-indigo-700 hover:underline"
                            >
                              Validate
                              <ExternalLink className="h-3 w-3" />
                            </Link>
                          </div>
                        ) : (
                          <button
                            type="button"
                            onClick={() => generateReceiptFromHistoryRow(row)}
                            disabled={downloadingReceiptCode === row.id}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                          >
                            <Receipt className="h-3 w-3" />
                            {downloadingReceiptCode === row.id ? 'Issuing...' : 'Issue Receipt'}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {activeTab === 'receipts' && isAuthenticated && (
        <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
          <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">{t('panels.employerReceiptsBox')}</h2>
              <p className="text-xs text-slate-500">
                Download cryptographically signed PDF receipts or open the public validation view to verify receipt
                integrity.
              </p>
            </div>
            <input
              type="text"
              aria-label="Search receipts"
              value={receiptSearch}
              onChange={(e) => setReceiptSearch(e.target.value)}
              placeholder="Filter receipt or certificate ID..."
              className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
            />
          </div>

          {myReceipts.length === 0 ? (
            <div className="p-6">
              <EmptyState
                icon={Receipt}
                title="No Verification Receipts Issued Yet"
                description="Verify any certificate and click Download Verification Receipt to generate your signed PDF audit record."
              />
            </div>
          ) : (
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Receipt ID</th>
                  <th className="px-5 py-3.5">Certificate ID</th>
                  <th className="px-5 py-3.5">Method</th>
                  <th className="px-5 py-3.5">Snapshot Outcome</th>
                  <th className="px-5 py-3.5">Verified (UTC)</th>
                  <th className="px-5 py-3.5">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {myReceipts.map((rcp) => (
                  <tr key={rcp.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3.5 font-mono font-bold text-slate-900">{rcp.receipt_code}</td>
                    <td className="px-5 py-3.5 font-mono text-indigo-700">{rcp.certificate_code || 'Unlinked PDF'}</td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={rcp.verification_method} />
                    </td>
                    <td className="px-5 py-3.5">
                      <StatusBadge status={rcp.verification_status} />
                    </td>
                    <td className="px-5 py-3.5 text-slate-500">{formatUtcTimestamp(rcp.verified_at)}</td>
                    <td className="px-5 py-3.5">
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => downloadReceiptPdf(rcp.receipt_code)}
                          disabled={downloadingReceiptCode === rcp.receipt_code}
                          className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800"
                        >
                          <Download className="h-3 w-3" />
                          Download PDF
                        </button>
                        <Link
                          to={`/receipts/${encodeURIComponent(rcp.receipt_code)}`}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-50"
                        >
                          Validate
                          <ExternalLink className="h-3 w-3" />
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {activeTab === 'legacy' && (
        <div className="rounded-2xl border border-sky-200 bg-sky-50/70 p-6 space-y-3 text-xs text-sky-950">
          <h2 className="text-sm font-bold">{t('panels.employerLegacyInfo')}</h2>
          <p>
            Employers can verify legacy certificates directly via <strong>Verify by ID</strong>,{' '}
            <strong>Scan QR Code</strong>, or <strong>Upload QR Image</strong>, and check exact unmodified PDF bytes under{' '}
            <strong>PDF Integrity Check</strong>.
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

      {activeTab === 'security' && (isAuthenticated ? <AccountSecurityPanel /> : <LanguagePreferencesCard />)}
    </DashboardLayout>
  )
}
