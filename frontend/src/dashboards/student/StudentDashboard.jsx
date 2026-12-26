import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  LayoutDashboard,
  Award,
  FileUp,
  UserCheck,
  Download,
  Eye,
  QrCode,
  Clock,
  Ban,
  Link2,
  Blocks,
  Bell,
  X,
  KeyRound,
} from 'lucide-react'
import DashboardLayout from '../../layouts/DashboardLayout'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import EmptyState from '../../components/common/EmptyState'
import AccountSecurityPanel from '../../components/common/AccountSecurityPanel'
import TransactionDetailsModal from '../../components/blockchain/TransactionDetailsModal'
import StudentLegacyPanel from '../../components/student/StudentLegacyPanel'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import { formatLocalizedDate, formatLocalizedNumber } from '../../utils/formatIntl'
import { normalizeLanguageCode } from '../../i18n/languages'

export default function StudentDashboard() {
  const { t, i18n } = useTranslation(['dashboards', 'common'])
  const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const { user } = useAuth()
  const [searchParams] = useSearchParams()
  const [activeTab, setActiveTab] = useState(() => searchParams.get('tab') || 'overview')
  const [profiles, setProfiles] = useState([])
  const [certificates, setCertificates] = useState([])
  const [transactions, setTransactions] = useState([])
  const [notifications, setNotifications] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const [linkToken, setLinkToken] = useState('')
  const [linkRegNo, setLinkRegNo] = useState('')
  const [linking, setLinking] = useState(false)

  const [previewPdf, setPreviewPdf] = useState(null)
  const [selectedTx, setSelectedTx] = useState(null)
  const [versionModal, setVersionModal] = useState(null)

  const loadStudentData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [profRes, certRes, txRes, notifRes] = await Promise.all([
        api.get('/students/me/profile'),
        api.get('/certificates'),
        api.get('/blockchain/transactions').catch(() => ({ data: [] })),
        api.get('/notifications').catch(() => ({ data: [] })),
      ])
      setProfiles(profRes.data || [])
      setCertificates(certRes.data || [])
      setTransactions(txRes.data || [])
      setNotifications(Array.isArray(notifRes.data) ? notifRes.data : (notifRes.data?.items || []))
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load student credentials.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadStudentData()
  }, [loadStudentData])

  const handleVerifyLink = async (e) => {
    e.preventDefault()
    setError('')
    setToast('')
    setLinking(true)
    try {
      const { data } = await api.post('/students/verify-link', {
        token: linkToken.trim(),
        registration_number: linkRegNo.trim(),
      })
      setToast(`Verified and linked student record ${data.registration_number}.`)
      setLinkToken('')
      setLinkRegNo('')
      await loadStudentData()
    } catch (err) {
      setError(err.message || 'Student account linking failed.')
    } finally {
      setLinking(false)
    }
  }

  const handleOpenPdf = async (cert, download = false) => {
    try {
      const endpoint = download ? `/certificates/${cert.id}/download` : `/certificates/${cert.id}/preview`
      const blobUrl = await fetchProtectedBlobUrl(endpoint)
      if (download) {
        const a = document.createElement('a')
        a.href = blobUrl
        a.download = `${cert.certificate_code}.pdf`
        a.click()
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
        await loadStudentData()
      } else {
        setPreviewPdf({ cert, url: blobUrl })
      }
    } catch (err) {
      setError(err.message || 'Could not access certificate PDF.')
    }
  }

  const handleDownloadQr = async (cert) => {
    try {
      const blobUrl = await fetchProtectedBlobUrl(`/certificates/${cert.id}/qr`)
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = `${cert.certificate_code}_qr.png`
      a.click()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
    } catch (err) {
      setError(err.message || 'Could not download QR code.')
    }
  }

  const handleOpenVersions = async (cert) => {
    try {
      const { data } = await api.get(`/certificates/${cert.id}/versions`)
      setVersionModal({ cert, versions: data || [] })
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Could not load certificate version history.')
    }
  }

  const pendingChainCount = certificates.filter(
    (c) => c.status === 'PENDING_BLOCKCHAIN_REGISTRATION' || c.status === 'GENERATED',
  ).length
  const registeredCount = certificates.filter((c) => c.status === 'BLOCKCHAIN_REGISTERED' || c.on_chain_anchored).length
  const revokedCount = certificates.filter((c) => c.status === 'REVOKED').length

  const navItems = [
    { id: 'overview', label: t('dashboards:student.nav.overview'), icon: LayoutDashboard },
    { id: 'certificates', label: t('dashboards:student.nav.certificates'), icon: Award, badge: certificates.length },
    { id: 'legacy', label: t('dashboards:student.nav.legacy'), icon: FileUp },
    { id: 'link', label: t('dashboards:student.nav.linkRecord'), icon: Link2 },
    { id: 'security', label: t('dashboards:student.nav.security'), icon: KeyRound },
  ]

  return (
    <DashboardLayout
      roleTitle={t('dashboards:shell.roleLabels.student')}
      roleSubtitle={`${user.fullName} • ${profiles[0]?.registration_number || t('dashboards:student.headerTitle')}`}
      navItems={navItems}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
      {error && (
        <div className="flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          <span>{error}</span>
          <button type="button" onClick={() => setError('')} className="font-semibold underline">
            {t('common:actions.close')}
          </button>
        </div>
      )}

      {toast && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="font-semibold underline">
            {t('common:actions.close')}
          </button>
        </div>
      )}

      {activeTab === 'overview' && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard
              title={t('dashboards:student.cards.issuedCerts')}
              value={formatLocalizedNumber(certificates.length, activeLang)}
              icon={UserCheck}
              accent="indigo"
            />
            <StatCard
              title={t('dashboards:student.cards.onChainAnchored')}
              value={formatLocalizedNumber(registeredCount, activeLang)}
              subtitle={`${certificates.length} total`}
              icon={Blocks}
              accent="emerald"
            />
            <StatCard
              title={t('dashboards:student.cards.legacyRequests')}
              value={formatLocalizedNumber(pendingChainCount, activeLang)}
              icon={Clock}
              accent="amber"
            />
            <StatCard
              title={t('dashboards:student.cards.unreadNotifs')}
              value={formatLocalizedNumber(revokedCount, activeLang)}
              icon={Ban}
              accent="rose"
            />
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <h2 className="text-base font-bold text-slate-900">{t('panels.studentDashProfiles')}</h2>
            {loading ? (
              <div className="h-24 animate-pulse rounded-xl bg-slate-100" />
            ) : profiles.length === 0 ? (
              <EmptyState
                icon={Link2}
                title={t('dashboards:student.linkForm.emptyTitle')}
                description={t('dashboards:student.linkForm.emptyDescription')}
                action={
                  <button
                    type="button"
                    onClick={() => setActiveTab('link')}
                    className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                  >
                    {t('dashboards:student.nav.linkRecord')}
                  </button>
                }
              />
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {profiles.map((p) => (
                  <div key={p.id} className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-bold text-indigo-700">{p.registration_number}</span>
                      <div className="flex flex-wrap items-center gap-1">
                        <StatusBadge status={p.academic_status} />
                        <StatusBadge status={p.link_status === 'VERIFIED' ? 'LINKED' : p.link_status} />
                      </div>
                    </div>
                    <p className="text-sm font-bold text-slate-900">{p.full_name}</p>
                    <p className="text-slate-600">
                      {p.program} &bull; {p.department}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {notifications.length > 0 && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
              <div className="flex items-center gap-2 text-sm font-bold text-slate-900">
                <Bell className="h-4 w-4 text-indigo-600" />
                Recent Credential &amp; Blockchain Notifications
              </div>
              {notifications.slice(0, 5).map((n) => (
                <div key={n.id} className="rounded-xl bg-slate-50 px-4 py-2.5 text-xs">
                  <p className="font-semibold text-slate-900">{n.title}</p>
                  <p className="text-slate-600">{n.message}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {activeTab === 'certificates' && (
        <div className="space-y-4">
          {certificates.length === 0 ? (
            <EmptyState
              icon={Award}
              title="No Certificates Available"
              description="Finalized certificates issued by your verified institution will appear here for preview and download."
            />
          ) : (
            <div className="grid gap-5 md:grid-cols-2">
              {certificates.map((cert) => {
                const matchingTx = transactions.find(
                  (t) => t.certificate_id === cert.id || (cert.blockchain_tx_hash && t.tx_hash === cert.blockchain_tx_hash),
                )
                return (
                  <div key={cert.id} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <span className="font-mono text-xs font-bold text-indigo-700">{cert.certificate_code}</span>
                        <h3 className="mt-1 text-base font-bold text-slate-900">
                          {cert.certificate_title || cert.degree_or_course}
                        </h3>
                        <p className="text-xs text-slate-500">
                          {cert.institution_name} &bull; {formatLocalizedDate(cert.issue_date, activeLang)}
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <StatusBadge status={cert.status} />
                        {cert.version > 1 && (
                          <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                            v{cert.version} Replacement
                          </span>
                        )}
                        {cert.is_superseded && (
                          <span className="rounded-full bg-orange-50 px-2 py-0.5 text-[10px] font-semibold text-orange-800">
                            Superseded
                          </span>
                        )}
                      </div>
                    </div>

                    {cert.status === 'REVOKED' && (
                      <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-[11px] text-red-900">
                        <strong>Revoked Credential:</strong> Retained in your historical record for transparency
                        {cert.revoked_at ? ` (confirmed ${new Date(cert.revoked_at).toLocaleDateString()})` : ''}.
                      </div>
                    )}

                    <div className="rounded-xl bg-slate-50 p-3 text-[11px] text-slate-600 space-y-1">
                      <p>
                        <strong>Program:</strong> {cert.degree_or_course} ({cert.department})
                      </p>
                      <p className="truncate font-mono">
                        <strong>SHA-256:</strong> {cert.document_hash_sha256}
                      </p>
                      {cert.blockchain_tx_hash && (
                        <p className="truncate font-mono text-emerald-800">
                          <strong>Tx Hash:</strong> {cert.blockchain_tx_hash} (Block #{cert.blockchain_block_number})
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
                      <button
                        type="button"
                        onClick={() => handleOpenPdf(cert, false)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        {t('common:actions.preview')}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleOpenPdf(cert, true)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                      >
                        <Download className="h-3.5 w-3.5" />
                        {t('dashboards:student.certs.downloadPdf')}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDownloadQr(cert)}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <QrCode className="h-3.5 w-3.5" />
                        QR
                      </button>
                      <Link
                        to={`/verify/${cert.certificate_code}`}
                        className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                      >
                        {t('dashboards:student.certs.openPublicVerify')}
                      </Link>
                      {(cert.version > 1 || cert.is_superseded || cert.replaced_certificate_id) && (
                        <button
                          type="button"
                          onClick={() => handleOpenVersions(cert)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          Version History
                        </button>
                      )}
                      {matchingTx && (
                        <button
                          type="button"
                          onClick={() => setSelectedTx(matchingTx)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800"
                        >
                          <Blocks className="h-3.5 w-3.5" />
                          Tx Details
                        </button>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {activeTab === 'link' && (
        <form
          onSubmit={handleVerifyLink}
          className="max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4"
          data-testid="student-link-record-form"
        >
          <div>
            <h2 className="text-base font-bold text-slate-900">{t('panels.studentDashLinkRecord')}</h2>
            <p className="mt-1 text-xs text-slate-500">
              {t('dashboards:student.linkForm.subtitle')}
            </p>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700">
              {t('dashboards:student.linkForm.regNoLabel')}
            </label>
            <input
              type="text"
              required
              value={linkRegNo}
              onChange={(e) => setLinkRegNo(e.target.value)}
              placeholder="e.g., HIT2026001"
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700">
              {t('dashboards:student.linkForm.tokenLabel')}
            </label>
            <input
              type="text"
              required
              value={linkToken}
              onChange={(e) => setLinkToken(e.target.value)}
              placeholder={t('dashboards:student.linkForm.tokenPlaceholder')}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3.5 py-2 font-mono text-xs"
            />
          </div>
          <button
            type="submit"
            disabled={linking}
            className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {linking ? t('dashboards:student.linkForm.verifyingBtn') : t('dashboards:student.linkForm.submitBtn')}
          </button>
        </form>
      )}

      {activeTab === 'legacy' && <StudentLegacyPanel onDataChanged={loadStudentData} />}

      {activeTab === 'security' && <AccountSecurityPanel />}

      {previewPdf && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <p className="text-sm font-bold text-slate-900">
                  {previewPdf.cert.certificate_title || previewPdf.cert.degree_or_course}
                </p>
                <p className="font-mono text-xs text-slate-500">{previewPdf.cert.certificate_code}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(previewPdf.url)
                  setPreviewPdf(null)
                }}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 bg-slate-100 p-4">
              <iframe src={previewPdf.url} title={previewPdf.cert.certificate_code} className="h-full w-full rounded-lg bg-white" />
            </div>
          </div>
        </div>
      )}

      <TransactionDetailsModal tx={selectedTx} onClose={() => setSelectedTx(null)} />

      {versionModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="w-full max-w-2xl rounded-2xl bg-white p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="text-sm font-bold text-slate-900">
                Certificate Replacement Version Lineage
              </h3>
              <button
                type="button"
                onClick={() => setVersionModal(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="space-y-2.5 max-h-80 overflow-y-auto">
              {versionModal.versions.map((v) => (
                <div key={v.id} className="rounded-xl border border-slate-200 p-3.5 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-indigo-700">
                      v{v.version} &bull; {v.certificate_code}
                    </span>
                    <StatusBadge status={v.status} />
                  </div>
                  <p className="text-slate-600">{v.degree_or_course}</p>
                  {v.replacement_status && (
                    <p className="text-[11px] font-semibold text-indigo-700">
                      Replacement Status: {v.replacement_status}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  )
}
