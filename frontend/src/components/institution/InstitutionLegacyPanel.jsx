import { useCallback, useEffect, useState } from 'react'
import {
  Search,
  Eye,
  Download,
  CheckCircle2,
  XCircle,
  MessageSquarePlus,
  Blocks,
  FileText,
  FileCheck2,
  UserCheck,
  ShieldAlert,
  Clock,
  X,
} from 'lucide-react'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useTranslation } from 'react-i18next'
import { submitRegisterCertificateTx } from '../../services/blockchainService'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'
import ConfirmModal from '../common/ConfirmModal'
import StatCard from '../common/StatCard'

const STATUS_FILTERS = [
  'ALL',
  'SUBMITTED',
  'UNDER_REVIEW',
  'ADDITIONAL_INFORMATION_REQUIRED',
  'INSTITUTION_VERIFIED',
  'BLOCKCHAIN_PENDING',
  'BLOCKCHAIN_REGISTERED',
  'REJECTED',
  'REVOKED',
]

export default function InstitutionLegacyPanel({ institution, onUpdated }) {
  const { t } = useTranslation('dashboards')
  const [data, setData] = useState({ items: [], total: 0, page: 1, page_size: 12, counts: {} })
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('ALL')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const [selectedReq, setSelectedReq] = useState(null)
  const [previewDoc, setPreviewDoc] = useState(null)
  const [modalAction, setModalAction] = useState(null)
  const [reasonInput, setReasonInput] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [anchoringId, setAnchoringId] = useState(null)

  const canReviewAndIssue = institution?.status === 'APPROVED' && institution?.can_issue_certificates
  const canAnchorBlockchain = canReviewAndIssue && institution?.wallet_verified && institution?.blockchain_authorized

  const loadQueue = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = { page, page_size: 12 }
      if (statusFilter !== 'ALL') params.status_filter = statusFilter
      if (search.trim()) params.search = search.trim()
      const res = await api.get('/legacy/institution/requests', { params })
      const payload = res.data || { items: [], total: 0, counts: {} }
      setData(payload)
      setSelectedReq((prev) => {
        if (!prev) return payload.items[0] || null
        return payload.items.find((r) => r.id === prev.id) || payload.items[0] || null
      })
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load legacy verification queue.')
    } finally {
      setLoading(false)
    }
  }, [page, search, statusFilter])

  useEffect(() => {
    loadQueue()
  }, [loadQueue])

  const handleMarkUnderReview = async (reqItem) => {
    setError('')
    setToast('')
    try {
      const res = await api.post(`/legacy/institution/requests/${reqItem.id}/review`, {})
      setSelectedReq(res.data)
      setToast(`Request ${reqItem.request_code} marked as Under Review.`)
      await loadQueue()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Could not update request status.')
    }
  }

  const handleConfirmDecision = async () => {
    if (!modalAction?.req) return
    if (modalAction.requireReason && reasonInput.trim().length < 5) {
      setError('Please enter detailed remarks (at least 5 characters).')
      return
    }
    setSubmitting(true)
    setError('')
    setToast('')
    try {
      let endpoint = ''
      let body = {}
      if (modalAction.type === 'approve') {
        endpoint = `/legacy/institution/requests/${modalAction.req.id}/approve`
        body = reasonInput.trim() ? { remarks: reasonInput.trim() } : {}
      } else if (modalAction.type === 'reject') {
        endpoint = `/legacy/institution/requests/${modalAction.req.id}/reject`
        body = { reason: reasonInput.trim() }
      } else if (modalAction.type === 'request-info') {
        endpoint = `/legacy/institution/requests/${modalAction.req.id}/request-info`
        body = { reason: reasonInput.trim() }
      }
      const res = await api.post(endpoint, body)
      setToast(`Request ${res.data.request_code} transitioned cleanly to ${res.data.status}.`)
      setModalAction(null)
      setReasonInput('')
      setSelectedReq(res.data)
      await loadQueue()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Decision action failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleAnchorLegacyBlockchain = async (reqItem) => {
    setError('')
    setToast('')
    setAnchoringId(reqItem.id)
    try {
      const { data: prep } = await api.post(`/legacy/institution/requests/${reqItem.id}/blockchain/prepare`)
      const txResult = await submitRegisterCertificateTx({
        contractAddress: prep.contract_address,
        abi: prep.abi,
        certificateIdBytes32: prep.on_chain_certificate_id,
        documentHashBytes32: prep.document_hash_bytes32,
        expectedChainId: prep.chain_id,
        expectedSender: prep.issuer_wallet,
      })
      const { data: txRow } = await api.post(`/legacy/institution/requests/${reqItem.id}/blockchain/submit-tx`, {
        tx_hash: txResult.txHash,
        sender_wallet: txResult.senderWallet,
      })
      setToast(
        txRow.status === 'CONFIRMED'
          ? `Legacy credential ${reqItem.request_code} registered on-chain at block #${txRow.block_number}.`
          : `Transaction ${txRow.tx_hash} submitted (status: ${txRow.status}).`,
      )
      await loadQueue()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Blockchain anchoring for legacy certificate failed.')
    } finally {
      setAnchoringId(null)
    }
  }

  const handleOpenBlob = async (path, title, mime = 'application/pdf', download = false) => {
    setError('')
    try {
      const url = await fetchProtectedBlobUrl(path)
      if (download) {
        const a = document.createElement('a')
        a.href = url
        a.download = title
        a.click()
        setTimeout(() => URL.revokeObjectURL(url), 1500)
        return
      }
      setPreviewDoc({ url, title, isImage: mime?.startsWith('image/') })
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Could not load document.')
    }
  }

  const c = data.counts || {}
  const pendingTotal = (c.SUBMITTED || 0) + (c.UNDER_REVIEW || 0) + (c.ADDITIONAL_INFORMATION_REQUIRED || 0)
  const totalPages = Math.max(1, Math.ceil((data.total || 0) / (data.page_size || 12)))

  return (
    <div className="space-y-6">
      {!canReviewAndIssue && (
        <div className="flex items-start gap-3 rounded-2xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-950">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-orange-700" />
          <div>
            <p className="font-bold">Legacy Verification Actions Restricted</p>
            <p className="mt-0.5">
              Only active APPROVED institutions can review, approve, reject, or anchor legacy credentials on-chain.
              Suspended institutions may inspect historical requests in read-only mode.
            </p>
          </div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard title="Pending Reviews" value={pendingTotal} icon={Clock} accent="amber" />
        <StatCard
          title="Institution Verified"
          value={(c.INSTITUTION_VERIFIED || 0) + (c.BLOCKCHAIN_PENDING || 0)}
          subtitle="Ready for on-chain anchoring"
          icon={CheckCircle2}
          accent="sky"
        />
        <StatCard
          title="Blockchain Registered"
          value={c.BLOCKCHAIN_REGISTERED || 0}
          icon={Blocks}
          accent="emerald"
        />
        <StatCard title="Rejected Requests" value={c.REJECTED || 0} icon={XCircle} accent="rose" />
      </div>

      {error && (
        <div className="flex items-center justify-between rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          <span>{error}</span>
          <button type="button" onClick={() => setError('')} className="font-semibold underline">
            Dismiss
          </button>
        </div>
      )}

      {toast && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          <span>{toast}</span>
          <button type="button" onClick={() => setToast('')} className="font-semibold underline">
            Dismiss
          </button>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setPage(1)
              setSearch(e.target.value)
            }}
            placeholder="Search request ID, student name, reg no, original cert #..."
            className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2 text-xs"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => {
            setPage(1)
            setStatusFilter(e.target.value)
          }}
          className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
        >
          {STATUS_FILTERS.map((st) => (
            <option key={st} value={st}>
              {st === 'ALL' ? 'All Legacy Statuses' : st.replaceAll('_', ' ')}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="h-44 animate-pulse rounded-2xl bg-slate-200/70" />
          <div className="h-44 animate-pulse rounded-2xl bg-slate-200/70" />
        </div>
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={FileText}
          title="No Legacy Requests Matching Filters"
          description="Student legacy verification requests targeted to your institution will appear here."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-2.5 lg:col-span-5">
            {data.items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setSelectedReq(item)}
                className={`w-full rounded-2xl border p-4 text-left transition ${
                  selectedReq?.id === item.id
                    ? 'border-indigo-400 bg-indigo-50/40 shadow-xs'
                    : 'border-slate-200 bg-white hover:border-slate-300'
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold text-indigo-700">{item.request_code}</span>
                  <StatusBadge status={item.status} />
                </div>
                <p className="mt-1.5 text-sm font-bold text-slate-900">{item.claimed_student_name}</p>
                <p className="text-xs text-slate-600">
                  {item.claimed_degree_or_course} ({item.claimed_graduation_year})
                </p>
                <div className="mt-1.5 flex items-center justify-between text-[11px] text-slate-500">
                  <span className="font-mono">Reg: {item.claimed_registration_number}</span>
                  {item.institutional_comparison?.student_record_found && (
                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                      <UserCheck className="h-3 w-3" />
                      Ledger Match
                    </span>
                  )}
                </div>
              </button>
            ))}

            {totalPages > 1 && (
              <div className="flex items-center justify-between pt-2 text-xs text-slate-600">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                  className="rounded-lg border border-slate-300 px-3 py-1 disabled:opacity-50"
                >
                  Previous
                </button>
                <span>
                  Page {page} of {totalPages}
                </span>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-lg border border-slate-300 px-3 py-1 disabled:opacity-50"
                >
                  Next
                </button>
              </div>
            )}
          </div>

          <div className="lg:col-span-7">
            {selectedReq && (
              <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
                <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-bold text-indigo-700">{selectedReq.request_code}</span>
                      <StatusBadge status={selectedReq.status} />
                      <StatusBadge status="LEGACY_INSTITUTION_VERIFIED" />
                    </div>
                    <h3 className="mt-1.5 text-base font-bold text-slate-900">
                      {selectedReq.claimed_student_name} &mdash; {selectedReq.claimed_degree_or_course}
                    </h3>
                    <p className="text-xs text-slate-500">
                      Department: {selectedReq.claimed_department} &bull; Reg No:{' '}
                      <strong>{selectedReq.claimed_registration_number}</strong> &bull; Orig Cert #:{' '}
                      <strong className="font-mono">{selectedReq.original_certificate_number}</strong>
                    </p>
                  </div>
                </div>

                {selectedReq.institutional_comparison && (
                  <div
                    className={`rounded-xl border p-4 text-xs space-y-1.5 ${
                      selectedReq.institutional_comparison.student_record_found
                        ? 'border-emerald-200 bg-emerald-50/70 text-emerald-950'
                        : 'border-amber-200 bg-amber-50/70 text-amber-950'
                    }`}
                  >
                    <p className="font-bold">Institutional Student Directory Comparison</p>
                    {selectedReq.institutional_comparison.student_record_found ? (
                      <div className="space-y-0.5">
                        <p>
                          Matched Student: <strong>{selectedReq.institutional_comparison.matched_full_name}</strong> (
                          {selectedReq.institutional_comparison.matched_program}, Class of{' '}
                          {selectedReq.institutional_comparison.matched_graduation_year})
                        </p>
                        <p className="text-[11px]">
                          Name Match:{' '}
                          <strong>{selectedReq.institutional_comparison.name_matches ? 'YES' : 'DIFFERS'}</strong>
                          {' \u2022 '}Graduation Year Match:{' '}
                          <strong>
                            {selectedReq.institutional_comparison.graduation_year_matches ? 'YES' : 'DIFFERS'}
                          </strong>
                        </p>
                      </div>
                    ) : (
                      <p>
                        No digital student directory record matched registration number{' '}
                        <span className="font-mono font-semibold">{selectedReq.claimed_registration_number}</span>.
                        Verify against physical archive ledgers before approving.
                      </p>
                    )}
                  </div>
                )}

                <div className="rounded-xl bg-slate-50 p-3.5 text-[11px] text-slate-600 space-y-1">
                  <p>
                    <strong>Preserved Original PDF SHA-256:</strong>{' '}
                    <span className="font-mono break-all text-slate-900">{selectedReq.uploaded_pdf_hash_sha256}</span>
                  </p>
                  {selectedReq.suspicious_flag && (
                    <p className="font-semibold text-rose-700">
                      Alert: {selectedReq.suspicious_reason}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      handleOpenBlob(
                        `/legacy/requests/${selectedReq.id}/original-pdf`,
                        selectedReq.uploaded_pdf_filename || `${selectedReq.request_code}.pdf`,
                        'application/pdf',
                        false,
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Eye className="h-3.5 w-3.5" />
                    Preview Original PDF
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      handleOpenBlob(
                        `/legacy/requests/${selectedReq.id}/original-pdf?download=true`,
                        selectedReq.uploaded_pdf_filename || `${selectedReq.request_code}_original.pdf`,
                        'application/pdf',
                        true,
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Original
                  </button>
                  {selectedReq.has_verification_report && (
                    <button
                      type="button"
                      onClick={() =>
                        handleOpenBlob(
                          `/legacy/requests/${selectedReq.id}/report-pdf`,
                          `${selectedReq.request_code}_verification_report.pdf`,
                          'application/pdf',
                          true,
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" />
                      Download Verification Report
                    </button>
                  )}
                </div>

                {selectedReq.documents?.length > 0 && (
                  <div className="space-y-1.5">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">{t('panels.instLegacyDocs')}</h4>
                    <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                      {selectedReq.documents.map((d) => (
                        <div key={d.id} className="flex items-center justify-between px-3.5 py-2 text-xs">
                          <span className="truncate text-slate-800">
                            {d.original_filename}{' '}
                            <span className="text-[10px] text-slate-500">({d.document_category})</span>
                          </span>
                          <button
                            type="button"
                            onClick={() =>
                              handleOpenBlob(
                                `/legacy/requests/${selectedReq.id}/documents/${d.id}`,
                                d.original_filename,
                                d.mime_type,
                                false,
                              )
                            }
                            className="font-semibold text-indigo-600 hover:underline"
                          >
                            Preview
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {canReviewAndIssue && (
                  <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-4">
                    {selectedReq.status === 'SUBMITTED' && (
                      <button
                        type="button"
                        onClick={() => handleMarkUnderReview(selectedReq)}
                        className="rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        Mark Under Review
                      </button>
                    )}

                    {['SUBMITTED', 'UNDER_REVIEW', 'ADDITIONAL_INFORMATION_REQUIRED'].includes(selectedReq.status) && (
                      <>
                        <button
                          type="button"
                          onClick={() => {
                            setReasonInput('')
                            setModalAction({
                              type: 'request-info',
                              req: selectedReq,
                              title: 'Request Additional Information',
                              description: `Specify what clarifying document or registrar detail the student must upload for ${selectedReq.request_code}.`,
                              requireReason: true,
                              variant: 'primary',
                            })
                          }}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs font-semibold text-amber-900 hover:bg-amber-100"
                        >
                          <MessageSquarePlus className="h-3.5 w-3.5" />
                          Request Info
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setReasonInput('')
                            setModalAction({
                              type: 'approve',
                              req: selectedReq,
                              title: 'Approve Legacy Credential',
                              description: `Confirm ${selectedReq.claimed_student_name}'s original certificate (${selectedReq.original_certificate_number}) matches official institutional records. Original PDF stays unmodified.`,
                              requireReason: false,
                              variant: 'primary',
                            })
                          }}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve &amp; Issue Verification Report
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setReasonInput('')
                            setModalAction({
                              type: 'reject',
                              req: selectedReq,
                              title: 'Reject Legacy Verification Request',
                              description: `Provide a clear reason for rejecting ${selectedReq.request_code}.`,
                              requireReason: true,
                              variant: 'danger',
                            })
                          }}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-rose-700"
                        >
                          <XCircle className="h-3.5 w-3.5" />
                          Reject Request
                        </button>
                      </>
                    )}

                    {['INSTITUTION_VERIFIED', 'BLOCKCHAIN_PENDING'].includes(selectedReq.status) && (
                      <button
                        type="button"
                        disabled={!canAnchorBlockchain || anchoringId === selectedReq.id}
                        onClick={() => handleAnchorLegacyBlockchain(selectedReq)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                      >
                        <Blocks className="h-3.5 w-3.5" />
                        {anchoringId === selectedReq.id
                          ? 'Submitting On-Chain...'
                          : canAnchorBlockchain
                            ? 'Register Original SHA-256 on Blockchain'
                            : 'Authorize Institution Wallet First'}
                      </button>
                    )}
                  </div>
                )}

                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">{t('panels.instLegacyAudit')}</h4>
                  <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                    {(selectedReq.audit_logs || []).map((a) => (
                      <div key={a.id} className="rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-[11px]">
                        <div className="flex justify-between gap-2">
                          <span className="font-semibold text-slate-800">
                            {a.action} ({a.previous_status || 'NEW'} &rarr; {a.new_status})
                          </span>
                          <span className="text-slate-400">{new Date(a.created_at).toLocaleString()}</span>
                        </div>
                        {a.remarks && <p className="text-slate-600 mt-0.5">{a.remarks}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      <ConfirmModal
        open={Boolean(modalAction)}
        title={modalAction?.title}
        description={modalAction?.description}
        variant={modalAction?.variant || 'primary'}
        confirmLabel={submitting ? 'Processing...' : 'Confirm Decision'}
        onConfirm={handleConfirmDecision}
        onClose={() => {
          setModalAction(null)
          setReasonInput('')
        }}
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Remarks / Reason {modalAction?.requireReason ? '*' : '(Optional)'}
          </label>
          <textarea
            rows={3}
            value={reasonInput}
            onChange={(e) => setReasonInput(e.target.value)}
            placeholder="Recorded in legacy verification timeline and permanent audit trail..."
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
        </div>
      </ConfirmModal>

      {previewDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <p className="text-sm font-bold text-slate-900">{previewDoc.title}</p>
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
              {previewDoc.isImage ? (
                <img src={previewDoc.url} alt={previewDoc.title} className="max-h-full object-contain" />
              ) : (
                <iframe src={previewDoc.url} title={previewDoc.title} className="h-full w-full rounded-lg bg-white" />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
