import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import {
  LayoutDashboard,
  Building2,
  ShieldAlert,
  Blocks,
  ScrollText,
  CheckCircle2,
  Clock,
  Ban,
  Search,
  Eye,
  Download,
  ArrowLeft,
  FileText,
  X,
  RefreshCw,
  Users,
  Award,
  BarChart3,
  Activity,
  KeyRound,
} from 'lucide-react'
import DashboardLayout from '../../layouts/DashboardLayout'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import ConfirmModal from '../../components/common/ConfirmModal'
import EmptyState from '../../components/common/EmptyState'
import AccountSecurityPanel from '../../components/common/AccountSecurityPanel'
import AdminBlockchainPanel from '../../components/admin/AdminBlockchainPanel'
import AdminLegacyMonitorPanel from '../../components/admin/AdminLegacyMonitorPanel'
import AdminRevocationGovernancePanel from '../../components/admin/AdminRevocationGovernancePanel'
import AdminAnalyticsPanel from '../../components/admin/AdminAnalyticsPanel'
import AdminSystemHealthPanel from '../../components/admin/AdminSystemHealthPanel'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { formatLocalizedDateTime, formatLocalizedNumber } from '../../utils/formatIntl'
import { normalizeLanguageCode } from '../../i18n/languages'

export default function SuperAdminDashboard() {
  const { t, i18n } = useTranslation(['dashboards', 'common'])
  const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const [searchParams] = useSearchParams()
  const [activeTab, setActiveTab] = useState(() => searchParams.get('tab') || 'overview')
  const [analytics, setAnalytics] = useState(null)
  const [instResponse, setInstResponse] = useState({ items: [], total: 0, page: 1, page_size: 10, counts: {} })
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [searchTerm, setSearchTerm] = useState('')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [errorBanner, setErrorBanner] = useState('')
  const [toastBanner, setToastBanner] = useState('')

  const [selectedDossier, setSelectedDossier] = useState(null)
  const [dossierLoading, setDossierLoading] = useState(false)
  const [previewDoc, setPreviewDoc] = useState(null)

  const [auditLogs, setAuditLogs] = useState([])
  const [revRequests, setRevRequests] = useState([])

  const [modalAction, setModalAction] = useState(null)
  const [actionReason, setActionReason] = useState('')
  const [submittingAction, setSubmittingAction] = useState(false)

  const loadDashboardData = useCallback(async () => {
    setLoading(true)
    setErrorBanner('')
    try {
      const params = { page, page_size: 8 }
      if (statusFilter !== 'ALL') params.status = statusFilter
      if (searchTerm.trim()) params.search = searchTerm.trim()

      const [analyticsRes, instRes, auditRes, revRes] = await Promise.all([
        api.get('/admin/analytics'),
        api.get('/admin/institutions', { params }),
        api.get('/audit-logs', { params: { limit: 40 } }),
        api.get('/admin/revocation-requests'),
      ])
      setAnalytics(analyticsRes.data)
      setInstResponse(instRes.data)
      setAuditLogs(auditRes.data)
      setRevRequests(revRes.data)
    } catch (err) {
      if (err?.canceled) return
      setErrorBanner(err.message || 'Failed to load Super Admin data from backend.')
    } finally {
      setLoading(false)
    }
  }, [page, statusFilter, searchTerm])

  useEffect(() => {
    loadDashboardData()
  }, [loadDashboardData])

  const openDossier = async (institutionId) => {
    setDossierLoading(true)
    setErrorBanner('')
    try {
      const { data } = await api.get(`/admin/institutions/${institutionId}`)
      setSelectedDossier(data)
      setActiveTab('trust')
    } catch (err) {
      setErrorBanner(err.message || 'Could not load institution review dossier.')
    } finally {
      setDossierLoading(false)
    }
  }

  const handleOpenDoc = async (institutionId, doc, download = false) => {
    try {
      const blobUrl = await fetchProtectedBlobUrl(
        `/admin/institutions/${institutionId}/documents/${doc.id}?download=${download}`,
      )
      if (download) {
        const a = document.createElement('a')
        a.href = blobUrl
        a.download = doc.original_filename
        a.click()
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
      } else {
        setPreviewDoc({ doc, url: blobUrl })
      }
    } catch (err) {
      setErrorBanner(err.message || 'Unable to access protected document.')
    }
  }

  const handleConfirmTrustAction = async () => {
    if (!modalAction) return
    const { endpoint, method = 'post', targetId, requireReason } = modalAction
    if (requireReason && actionReason.trim().length < 5) {
      setErrorBanner('Please enter at least 5 characters for the administrative reason.')
      return
    }

    setSubmittingAction(true)
    setErrorBanner('')
    try {
      const payload = actionReason.trim() ? { reason: actionReason.trim() } : undefined
      if (method === 'patch') {
        await api.patch(endpoint, payload)
      } else {
        await api.post(endpoint, payload)
      }
      setModalAction(null)
      setActionReason('')
      await loadDashboardData()
      if (selectedDossier && selectedDossier.institution.id === targetId) {
        await openDossier(targetId)
      }
      setToastBanner(`Action completed: ${modalAction.title}`)
    } catch (err) {
      if (err?.canceled) return
      setErrorBanner(err.message || 'Administrative action failed.')
    } finally {
      setSubmittingAction(false)
    }
  }

  const counts = instResponse.counts || {}
  const pendingOrReviewCount = (counts.PENDING || 0) + (counts.UNDER_REVIEW || 0)

  const navItems = [
    { id: 'overview', label: t('dashboards:admin.nav.overview'), icon: LayoutDashboard },
    { id: 'trust', label: t('dashboards:admin.nav.institutions'), icon: Building2, badge: pendingOrReviewCount },
    { id: 'revocations', label: t('dashboards:admin.nav.revocations'), icon: ShieldAlert, badge: revRequests.length },
    { id: 'blockchain', label: t('dashboards:admin.nav.blockchain'), icon: Blocks },
    { id: 'legacy', label: t('dashboards:admin.nav.legacy'), icon: FileText },
    { id: 'analytics', label: t('dashboards:admin.nav.analytics'), icon: BarChart3 },
    { id: 'health', label: t('admin.nav.systemHealth'), icon: Activity },
    { id: 'audit', label: t('dashboards:admin.nav.auditLogs'), icon: ScrollText },
    { id: 'security', label: t('dashboards:admin.nav.security'), icon: KeyRound },
  ]

  const totalPages = Math.max(1, Math.ceil((instResponse.total || 0) / (instResponse.page_size || 8)))

  return (
    <DashboardLayout
      roleTitle={t('dashboards:shell.roleLabels.admin')}
      roleSubtitle={t('dashboards:admin.headerTitle')}
      navItems={navItems}
      activeTab={activeTab}
      onSelectTab={(tab) => {
        setActiveTab(tab)
        if (tab !== 'trust') setSelectedDossier(null)
      }}
    >
      {errorBanner && (
        <div className="flex items-center justify-between gap-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          <span>{errorBanner}</span>
          <button type="button" onClick={() => setErrorBanner('')} className="font-semibold underline">
            {t('common:actions.close')}
          </button>
        </div>
      )}

      {toastBanner && (
        <div className="flex items-center justify-between gap-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          <span>{toastBanner}</span>
          <button type="button" onClick={() => setToastBanner('')} className="font-semibold underline">
            {t('common:actions.close')}
          </button>
        </div>
      )}

      {activeTab === 'overview' && (
        <div className="space-y-6">
          {loading && !analytics ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              {[1, 2, 3, 4].map((n) => (
                <div key={n} className="h-28 animate-pulse rounded-2xl border border-slate-200 bg-white" />
              ))}
            </div>
          ) : (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <StatCard
                title={t('dashboards:admin.metrics.totalInstitutions')}
                value={formatLocalizedNumber(analytics?.total_institutions ?? 0, activeLang)}
                subtitle={`${formatLocalizedNumber(analytics?.approved_institutions ?? 0, activeLang)} ${t('common:statuses.APPROVED')}`}
                icon={Building2}
                accent="indigo"
              />
              <StatCard
                title={t('dashboards:admin.metrics.pendingReview')}
                value={formatLocalizedNumber((analytics?.pending_institutions ?? 0) + (analytics?.under_review_institutions ?? 0), activeLang)}
                subtitle={`${analytics?.pending_institutions ?? 0} ${t('common:statuses.PENDING')} • ${analytics?.under_review_institutions ?? 0} ${t('common:statuses.UNDER_REVIEW')}`}
                icon={Clock}
                accent="amber"
              />
              <StatCard
                title={t('dashboards:admin.metrics.approvedInstitutions')}
                value={formatLocalizedNumber(analytics?.approved_institutions ?? 0, activeLang)}
                subtitle={t('common:statuses.APPROVED')}
                icon={CheckCircle2}
                accent="emerald"
              />
              <StatCard
                title={t('dashboards:admin.metrics.rejectedSuspended')}
                value={formatLocalizedNumber((analytics?.rejected_institutions ?? 0) + (analytics?.suspended_institutions ?? 0), activeLang)}
                subtitle={`${analytics?.rejected_institutions ?? 0} ${t('common:statuses.REJECTED')} • ${analytics?.suspended_institutions ?? 0} ${t('common:statuses.SUSPENDED')}`}
                icon={Ban}
                accent="rose"
              />
            </div>
          )}

          {analytics && (
            <div className="grid gap-4 sm:grid-cols-3">
              <StatCard
                title={t('dashboards:admin.metrics.legacySubmissions')}
                value={formatLocalizedNumber(analytics.total_students ?? 0, activeLang)}
                subtitle="PostgreSQL"
                icon={Users}
                accent="sky"
              />
              <StatCard
                title={t('dashboards:admin.metrics.totalCertificates')}
                value={formatLocalizedNumber(analytics.total_certificates ?? 0, activeLang)}
                subtitle="SHA-256 PDF"
                icon={Award}
                accent="indigo"
              />
              <StatCard
                title={t('dashboards:admin.metrics.openReconciliations')}
                value={formatLocalizedNumber(analytics.pending_blockchain_certificates ?? 0, activeLang)}
                subtitle={t('common:statuses.BLOCKCHAIN_PENDING')}
                icon={Clock}
                accent="amber"
              />
            </div>
          )}

          <div className="grid gap-6 lg:grid-cols-12">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs lg:col-span-7">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900">{t('dashboards:admin.institutions.title')}</h2>
                  <p className="text-xs text-slate-500">PostgreSQL</p>
                </div>
                <button
                  type="button"
                  onClick={() => setActiveTab('trust')}
                  className="text-xs font-semibold text-indigo-600 hover:underline"
                >
                  {t('common:actions.view')} &rarr;
                </button>
              </div>
              <div className="mt-4 space-y-2.5">
                {instResponse.items.length === 0 ? (
                  <EmptyState
                    icon={Building2}
                    title={t('common:empty.defaultTitle')}
                    description={t('common:empty.defaultDescription')}
                  />
                ) : (
                  instResponse.items.slice(0, 5).map(({ institution, primary_representative }) => (
                    <div
                      key={institution.id}
                      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-100 bg-slate-50 p-3.5 text-xs"
                    >
                      <div>
                        <p className="font-semibold text-slate-900">
                          {institution.name}{' '}
                          <span className="font-mono text-slate-500">({institution.institution_code})</span>
                        </p>
                        <p className="mt-0.5 text-slate-500">
                          {primary_representative?.full_name || 'N/A'} &bull; {institution.institution_type}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={institution.status} />
                        <button
                          type="button"
                          onClick={() => openDossier(institution.id)}
                          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                        >
                          {t('dashboards:admin.institutions.reviewBtn')}
                        </button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs lg:col-span-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">{t('dashboards:admin.nav.auditLogs')}</h2>
                <button
                  type="button"
                  onClick={loadDashboardData}
                  className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-900"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  {t('common:actions.refresh')}
                </button>
              </div>
              <div className="mt-4 space-y-2.5">
                {auditLogs.slice(0, 6).map((log) => (
                  <div key={log.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-indigo-700">{log.action}</span>
                      <span className="text-[11px] text-slate-400">
                        {formatLocalizedDateTime(log.created_at, activeLang)}
                      </span>
                    </div>
                    <p className="mt-1 text-slate-600">
                      Entity: {log.entity_type} &bull; Role: {log.actor_role || 'SYSTEM'}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {analytics && (
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs lg:col-span-5 space-y-4">
                <h2 className="text-base font-bold text-slate-900">{t('panels.adminDashCertByInst')}</h2>
                <div className="space-y-2 text-xs">
                  <p className="font-semibold text-slate-600 uppercase tracking-wider text-[11px]">By Institution</p>
                  {(analytics.certificates_by_institution || []).length === 0 ? (
                    <p className="text-slate-500">No finalized certificates yet.</p>
                  ) : (
                    analytics.certificates_by_institution.map((row) => (
                      <div key={row.institution_code} className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                        <span className="font-medium text-slate-800">
                          {row.institution_name} ({row.institution_code})
                        </span>
                        <span className="font-mono font-bold text-indigo-700">{row.count}</span>
                      </div>
                    ))
                  )}
                </div>
                <div className="space-y-2 border-t border-slate-100 pt-3 text-xs">
                  <p className="font-semibold text-slate-600 uppercase tracking-wider text-[11px]">By Type</p>
                  {(analytics.certificates_by_type || []).length === 0 ? (
                    <p className="text-slate-500">No certificate types recorded yet.</p>
                  ) : (
                    analytics.certificates_by_type.map((row) => (
                      <div key={row.certificate_type} className="flex justify-between rounded-lg bg-slate-50 px-3 py-2">
                        <span className="font-medium text-slate-800">{row.certificate_type.replaceAll('_', ' ')}</span>
                        <span className="font-mono font-bold text-slate-900">{row.count}</span>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs lg:col-span-7 space-y-3">
                <div>
                  <h2 className="text-base font-bold text-slate-900">
                    {t('panels.adminDashRecentCerts')}
                  </h2>
                  <p className="text-xs text-slate-500">
                    Read-only inspection without exposing unnecessary student personal information.
                  </p>
                </div>
                {(analytics.recent_certificates || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No certificates generated yet.</p>
                ) : (
                  <div className="space-y-2">
                    {analytics.recent_certificates.map((cert) => (
                      <div
                        key={cert.id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs"
                      >
                        <div>
                          <p className="font-mono font-bold text-indigo-700">{cert.certificate_code}</p>
                          <p className="text-slate-700">
                            {cert.masked_student_name} &bull; {cert.degree_or_course} &bull; {cert.institution_name}
                          </p>
                        </div>
                        <StatusBadge status={cert.status} />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'trust' && !selectedDossier && (
        <div className="space-y-4">
          <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-5 sm:flex-row sm:items-center sm:justify-between">
            <div className="relative flex-1 max-w-md">
              <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => {
                  setSearchTerm(e.target.value)
                  setPage(1)
                }}
                placeholder="Search by institution name, code, reg no, or city..."
                className="w-full rounded-xl border border-slate-200 py-2 pr-3 pl-9 text-sm outline-none focus:border-indigo-500"
              />
            </div>
            <div className="flex flex-wrap gap-1.5">
              {['ALL', 'PENDING', 'UNDER_REVIEW', 'APPROVED', 'REJECTED', 'SUSPENDED'].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => {
                    setStatusFilter(st)
                    setPage(1)
                  }}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    statusFilter === st
                      ? 'bg-indigo-600 text-white'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                  }`}
                >
                  {st.replace('_', ' ')} ({st === 'ALL' ? counts.total ?? 0 : counts[st] ?? 0})
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
            <table className="min-w-full divide-y divide-slate-200 text-left text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-5 py-3.5">Institution</th>
                  <th className="px-5 py-3.5">Type &amp; Registered</th>
                  <th className="px-5 py-3.5">Representative</th>
                  <th className="px-5 py-3.5">Status</th>
                  <th className="px-5 py-3.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {instResponse.items.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-xs text-slate-500">
                      No institutions match the current filter.
                    </td>
                  </tr>
                ) : (
                  instResponse.items.map(({ institution, primary_representative, documents_count }) => (
                    <tr key={institution.id} className="hover:bg-slate-50/70">
                      <td className="px-5 py-4">
                        <p className="font-semibold text-slate-900">{institution.name}</p>
                        <p className="text-xs text-slate-500">
                          <span className="font-mono">{institution.institution_code}</span> &bull;{' '}
                          {institution.registration_number} &bull; {documents_count} doc(s)
                        </p>
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-600">
                        <p>{institution.institution_type}</p>
                        <p className="text-slate-400">{new Date(institution.created_at).toLocaleDateString()}</p>
                      </td>
                      <td className="px-5 py-4 text-xs text-slate-700">
                        <p className="font-medium">{primary_representative?.full_name || 'N/A'}</p>
                        <p className="text-slate-500">{primary_representative?.official_email || ''}</p>
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex flex-col gap-1 items-start">
                          <StatusBadge status={institution.status} />
                          {institution.correction_requested && (
                            <span className="text-[10px] font-semibold text-amber-700">Corrections Requested</span>
                          )}
                        </div>
                      </td>
                      <td className="px-5 py-4 text-right">
                        <button
                          type="button"
                          onClick={() => openDossier(institution.id)}
                          className="rounded-xl bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                        >
                          Open Review Dossier
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>
              Page {page} of {totalPages} ({instResponse.total} total)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'trust' && selectedDossier && (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <button
              type="button"
              onClick={() => setSelectedDossier(null)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Institution List
            </button>
            <div className="flex flex-wrap gap-2">
              {selectedDossier.institution.status === 'PENDING' && (
                <button
                  type="button"
                  onClick={() =>
                    setModalAction({
                      endpoint: `/admin/institutions/${selectedDossier.institution.id}/review`,
                      method: 'patch',
                      targetId: selectedDossier.institution.id,
                      title: 'Mark Application Under Review',
                      description: 'Updates status to UNDER_REVIEW and notifies the institution.',
                      requireReason: false,
                    })
                  }
                  className="rounded-xl bg-amber-500 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-600"
                >
                  Mark Under Review
                </button>
              )}
              {(selectedDossier.institution.status === 'PENDING' ||
                selectedDossier.institution.status === 'UNDER_REVIEW') && (
                <>
                  <button
                    type="button"
                    onClick={() =>
                      setModalAction({
                        endpoint: `/admin/institutions/${selectedDossier.institution.id}/request-corrections`,
                        targetId: selectedDossier.institution.id,
                        title: 'Request Corrections / Additional Documents',
                        description: 'Keeps application under review and prompts the institution to update details.',
                        requireReason: true,
                      })
                    }
                    className="rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                  >
                    Request Corrections
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setModalAction({
                        endpoint: `/admin/institutions/${selectedDossier.institution.id}/approve`,
                        targetId: selectedDossier.institution.id,
                        title: `Approve ${selectedDossier.institution.name}?`,
                        description:
                          'Grants CertiChain platform issuance authorization (distinct from statutory government accreditation).',
                        requireReason: true,
                      })
                    }
                    className="rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    Approve Institution
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setModalAction({
                        endpoint: `/admin/institutions/${selectedDossier.institution.id}/reject`,
                        targetId: selectedDossier.institution.id,
                        title: `Reject ${selectedDossier.institution.name}?`,
                        description: 'Provide a clear reason; the institution can correct and resubmit.',
                        variant: 'danger',
                        requireReason: true,
                      })
                    }
                    className="rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700"
                  >
                    Reject
                  </button>
                </>
              )}
              {selectedDossier.institution.status === 'APPROVED' && (
                <button
                  type="button"
                  onClick={() =>
                    setModalAction({
                      endpoint: `/admin/institutions/${selectedDossier.institution.id}/suspend`,
                      targetId: selectedDossier.institution.id,
                      title: `Suspend ${selectedDossier.institution.name}?`,
                      description:
                        'Disables new certificate issuance. Previously issued certificates remain valid unless individually revoked.',
                      variant: 'danger',
                      requireReason: true,
                    })
                  }
                  className="rounded-xl bg-orange-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-orange-700"
                >
                  Suspend Institution
                </button>
              )}
              {selectedDossier.institution.status === 'SUSPENDED' && (
                <button
                  type="button"
                  onClick={() =>
                    setModalAction({
                      endpoint: `/admin/institutions/${selectedDossier.institution.id}/reactivate`,
                      targetId: selectedDossier.institution.id,
                      title: `Reactivate ${selectedDossier.institution.name}?`,
                      description: 'Restores CertiChain platform authorization for this institution.',
                      requireReason: true,
                    })
                  }
                  className="rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Reactivate Institution
                </button>
              )}
            </div>
          </div>

          {dossierLoading ? (
            <div className="h-48 animate-pulse rounded-2xl bg-white p-6" />
          ) : (
            <div className="grid gap-6 lg:grid-cols-12">
              <div className="space-y-6 lg:col-span-7">
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h2 className="text-lg font-bold text-slate-900">{selectedDossier.institution.name}</h2>
                      <p className="text-xs text-slate-500">
                        Code: <span className="font-mono">{selectedDossier.institution.institution_code}</span> &bull;
                        Reg: {selectedDossier.institution.registration_number}
                      </p>
                    </div>
                    <StatusBadge status={selectedDossier.institution.status} />
                  </div>

                  <dl className="grid gap-3 text-xs sm:grid-cols-2">
                    <div>
                      <dt className="text-slate-500">Type / Affiliation</dt>
                      <dd className="font-semibold text-slate-900">
                        {selectedDossier.institution.institution_type}
                        {selectedDossier.institution.affiliated_university
                          ? ` (${selectedDossier.institution.affiliated_university})`
                          : ''}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Established / Domain</dt>
                      <dd className="font-semibold text-slate-900">
                        {selectedDossier.institution.year_of_establishment || 'N/A'} &bull;{' '}
                        {selectedDossier.institution.official_domain}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Official Email &amp; Phone</dt>
                      <dd className="font-semibold text-slate-900">
                        {selectedDossier.institution.official_email || 'N/A'} &bull;{' '}
                        {selectedDossier.institution.contact_number || 'N/A'}
                      </dd>
                    </div>
                    <div>
                      <dt className="text-slate-500">Address</dt>
                      <dd className="font-semibold text-slate-900">
                        {[
                          selectedDossier.institution.address_line,
                          selectedDossier.institution.city,
                          selectedDossier.institution.state,
                          selectedDossier.institution.country,
                          selectedDossier.institution.postal_code,
                        ]
                          .filter(Boolean)
                          .join(', ')}
                      </dd>
                    </div>
                    <div className="sm:col-span-2">
                      <dt className="text-slate-500">Accreditation Details</dt>
                      <dd className="font-medium text-slate-800">
                        {selectedDossier.institution.accreditation_details || 'Not provided'}
                      </dd>
                    </div>
                  </dl>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
                  <h3 className="text-sm font-bold text-slate-900">
                    Submitted Supporting Documents ({selectedDossier.documents.length})
                  </h3>
                  {selectedDossier.documents.length === 0 ? (
                    <p className="text-xs text-slate-500">No documents uploaded yet.</p>
                  ) : (
                    selectedDossier.documents.map((doc) => (
                      <div
                        key={doc.id}
                        className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs"
                      >
                        <div className="flex items-center gap-2.5 min-w-0">
                          <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-slate-900">{doc.original_filename}</p>
                            <p className="text-[11px] text-slate-500">
                              {doc.document_type.replaceAll('_', ' ')} &bull;{' '}
                              {(doc.file_size_bytes / 1024).toFixed(1)} KB &bull; SHA-256:{' '}
                              <span className="font-mono">{doc.file_hash_sha256.slice(0, 12)}...</span>
                            </p>
                          </div>
                        </div>
                        <div className="flex gap-2">
                          <button
                            type="button"
                            onClick={() => handleOpenDoc(selectedDossier.institution.id, doc, false)}
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-semibold text-slate-700 hover:bg-slate-100"
                          >
                            <Eye className="h-3.5 w-3.5" />
                            Preview
                          </button>
                          <button
                            type="button"
                            onClick={() => handleOpenDoc(selectedDossier.institution.id, doc, true)}
                            className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1.5 font-semibold text-white hover:bg-indigo-700"
                          >
                            <Download className="h-3.5 w-3.5" />
                            Download
                          </button>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="space-y-6 lg:col-span-5">
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
                  <h3 className="text-sm font-bold text-slate-900">
                    Authorized Representatives ({selectedDossier.representatives.length})
                  </h3>
                  {selectedDossier.representatives.map((rep) => (
                    <div key={rep.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          {rep.full_name} {rep.is_primary ? '(Primary)' : ''}
                        </span>
                        <StatusBadge status={rep.is_active ? rep.invitation_status : 'SUSPENDED'} />
                      </div>
                      <p className="mt-1 text-slate-600">
                        {rep.designation} &bull; {rep.official_email} &bull; {rep.phone}
                      </p>
                    </div>
                  ))}
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
                  <h3 className="text-sm font-bold text-slate-900">{t('panels.adminDashVerTimeline')}</h3>
                  {selectedDossier.verification_history.map((item) => (
                    <div key={item.id} className="border-l-2 border-indigo-200 pl-3 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-slate-900">
                          {item.previous_status} &rarr; {item.new_status}
                        </span>
                        <span className="text-[11px] text-slate-400">
                          {new Date(item.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-slate-600">
                        {item.action_type} by {item.actor_name || 'System'}
                      </p>
                      {item.remarks && <p className="mt-0.5 italic text-slate-500">{item.remarks}</p>}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {activeTab === 'revocations' && <AdminRevocationGovernancePanel onUpdated={loadDashboardData} />}

      {activeTab === 'blockchain' && (
        <AdminBlockchainPanel
          institutions={instResponse.items || []}
          onRefreshDashboard={loadDashboardData}
          onError={setErrorBanner}
          onToast={setToastBanner}
        />
      )}

      {activeTab === 'legacy' && <AdminLegacyMonitorPanel />}

      {activeTab === 'analytics' && <AdminAnalyticsPanel />}

      {activeTab === 'health' && <AdminSystemHealthPanel />}

      {activeTab === 'security' && <AccountSecurityPanel />}

      {activeTab === 'audit' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
          <h2 className="text-base font-bold text-slate-900">{t('panels.adminDashAuditTrail')}</h2>
          {auditLogs.length === 0 ? (
            <p className="text-xs text-slate-500">No audit entries recorded yet.</p>
          ) : (
            auditLogs.map((log) => (
              <div key={log.id} className="rounded-xl border border-slate-200 p-3.5 text-xs">
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-mono font-bold text-indigo-700">{log.action}</span>
                  <span className="font-mono text-slate-400">{new Date(log.created_at).toLocaleString()}</span>
                </div>
                <p className="mt-1 text-slate-700">
                  <strong>Role:</strong> {log.actor_role || 'ANONYMOUS'} &bull; <strong>Entity:</strong>{' '}
                  {log.entity_type} {log.entity_id ? `(${log.entity_id})` : ''}
                </p>
                {log.metadata_json && (
                  <p className="mt-1 font-mono text-[11px] text-slate-500">{JSON.stringify(log.metadata_json)}</p>
                )}
              </div>
            ))
          )}
        </div>
      )}

      <ConfirmModal
        open={Boolean(modalAction)}
        title={modalAction?.title}
        description={modalAction?.description}
        variant={modalAction?.variant || 'primary'}
        confirmLabel={submittingAction ? 'Processing...' : 'Confirm'}
        onConfirm={handleConfirmTrustAction}
        onClose={() => {
          setModalAction(null)
          setActionReason('')
        }}
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Remarks / Reason {modalAction?.requireReason ? '*' : '(Optional)'}
          </label>
          <textarea
            rows={3}
            value={actionReason}
            onChange={(e) => setActionReason(e.target.value)}
            placeholder="Recorded in verification history, institution notification, and audit logs..."
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs outline-none focus:border-indigo-500"
          />
        </div>
      </ConfirmModal>

      {previewDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <p className="text-sm font-bold text-slate-900">{previewDoc.doc.original_filename}</p>
                <p className="text-xs text-slate-500">{previewDoc.doc.mime_type}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(previewDoc.url)
                  setPreviewDoc(null)
                }}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 bg-slate-100 p-4 overflow-auto flex items-center justify-center">
              {previewDoc.doc.mime_type.startsWith('image/') ? (
                <img src={previewDoc.url} alt={previewDoc.doc.original_filename} className="max-h-full object-contain" />
              ) : (
                <iframe src={previewDoc.url} title={previewDoc.doc.original_filename} className="h-full w-full rounded-lg bg-white" />
              )}
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  )
}
