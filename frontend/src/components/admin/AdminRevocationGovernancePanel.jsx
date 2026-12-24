import { useCallback, useEffect, useState } from 'react'
import { ShieldAlert, CheckCircle2, XCircle, RefreshCw, AlertTriangle, Download } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'
import ConfirmModal from '../common/ConfirmModal'

const REASON_CODES = [
  { value: 'INCORRECT_INFORMATION', label: 'Incorrect Certificate Information' },
  { value: 'DUPLICATE_ISSUANCE', label: 'Duplicate Issuance' },
  { value: 'ACADEMIC_CORRECTION', label: 'Academic Record Correction' },
  { value: 'ADMINISTRATIVE_CANCELLATION', label: 'Administrative Cancellation' },
  { value: 'UNAUTHORIZED_ISSUANCE', label: 'Confirmed Unauthorized Issuance' },
  { value: 'OTHER_AUTHORIZED_REASON', label: 'Other Authorized Reason' },
]

export default function AdminRevocationGovernancePanel({ onUpdated }) {
  const { t } = useTranslation('dashboards')
  const [requests, setRequests] = useState([])
  const [statusFilter, setStatusFilter] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const [directCertId, setDirectCertId] = useState('')
  const [directReasonCode, setDirectReasonCode] = useState('ADMINISTRATIVE_CANCELLATION')
  const [directReason, setDirectReason] = useState('')

  const [modal, setModal] = useState(null)
  const [remarks, setRemarks] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const loadRevocations = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = statusFilter ? { status_filter: statusFilter } : {}
      const { data } = await api.get('/revocations', { params })
      setRequests(data || [])
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load governance revocation requests.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter])

  useEffect(() => {
    loadRevocations()
  }, [loadRevocations])

  const handleConfirm = async () => {
    if (!modal) return
    if (remarks.trim().length < 5) {
      setError('Enter documented governance remarks (at least 5 characters).')
      return
    }
    setSubmitting(true)
    setError('')
    setToast('')
    try {
      if (modal.type === 'under-review') {
        await api.post(`/revocations/admin/${modal.rev.id}/under-review`, { remarks: remarks.trim() })
        setToast(`Request ${modal.rev.request_code} marked UNDER_REVIEW.`)
      } else if (modal.type === 'reject') {
        await api.post(`/revocations/admin/${modal.rev.id}/reject`, { remarks: remarks.trim() })
        setToast(`Request ${modal.rev.request_code} rejected cleanly.`)
      } else if (modal.type === 'execute') {
        const { data } = await api.post(`/revocations/admin/${modal.rev.id}/approve-and-execute`, {
          remarks: remarks.trim(),
        })
        setToast(`Emergency on-chain revocation finished (${data.request_status}) tx: ${data.blockchain_tx_hash}.`)
      } else if (modal.type === 'direct-emergency') {
        const { data } = await api.post(`/revocations/admin/certificates/${directCertId.trim()}/emergency`, {
          reason_code: directReasonCode,
          reason: remarks.trim(),
        })
        setDirectCertId('')
        setDirectReason('')
        setToast(`Direct emergency revocation confirmed (${data.request_status}).`)
      }
      setModal(null)
      setRemarks('')
      await loadRevocations()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Governance revocation operation failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">{error}</div>
      )}
      {toast && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">{toast}</div>
      )}

      <div className="rounded-2xl border border-rose-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex items-start gap-2.5">
          <AlertTriangle className="mt-0.5 h-5 w-5 text-rose-600 shrink-0" />
          <div>
            <h3 className="text-sm font-bold text-slate-900">{t('panels.adminRevEmergency')}</h3>
            <p className="text-xs text-slate-500">
              Executes <code className="font-mono">emergencyRevokeCertificate()</code> on{' '}
              <code className="font-mono">CertificateRegistry</code> using the platform admin governance signer. Cannot
              alter certificate hashes or restore revoked certificates.
            </p>
          </div>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <input
            type="text"
            value={directCertId}
            onChange={(e) => setDirectCertId(e.target.value)}
            placeholder="Target Certificate UUID..."
            className="rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs"
          />
          <select
            value={directReasonCode}
            onChange={(e) => setDirectReasonCode(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
          >
            {REASON_CODES.map((rc) => (
              <option key={rc.value} value={rc.value}>
                {rc.label}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={directReason}
            onChange={(e) => setDirectReason(e.target.value)}
            placeholder="Mandatory emergency justification (min 10 chars)..."
            className="rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
        </div>
        <button
          type="button"
          disabled={!directCertId.trim() || directReason.trim().length < 10}
          onClick={() => {
            setRemarks(directReason.trim())
            setModal({
              type: 'direct-emergency',
              title: 'Confirm Direct Emergency Revocation',
              description: `Irreversibly revoke certificate ${directCertId.trim()} on CertificateRegistry.sol.`,
              variant: 'danger',
            })
          }}
          className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
        >
          Execute Emergency Revocation
        </button>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-bold text-slate-900">{t('panels.adminRevQueue')}</h3>
          <div className="flex items-center gap-2">
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All Statuses</option>
              <option value="PENDING_ADMIN_APPROVAL">Pending Admin Approval</option>
              <option value="UNDER_REVIEW">Under Review</option>
              <option value="REVOKED">Revoked</option>
              <option value="REJECTED">Rejected</option>
              <option value="FAILED">Failed</option>
            </select>
            <button
              type="button"
              onClick={loadRevocations}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>
        </div>

        {loading ? (
          <div className="p-6 text-xs text-slate-500">Loading revocation requests...</div>
        ) : requests.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={ShieldAlert}
              title="No Governance Revocation Requests"
              description="Suspended-institution revocation requests and emergency revocations appear here."
            />
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {requests.map((r) => (
              <div key={r.id} className="p-5 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-indigo-700">{r.request_code || r.certificate_code}</span>
                    <StatusBadge status={r.request_status} />
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium">
                      {r.reason_category_label}
                    </span>
                    <span className="text-slate-500">{r.institution_name}</span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {r.has_supporting_doc && (
                      <button
                        type="button"
                        onClick={async () => {
                          const url = await fetchProtectedBlobUrl(`/revocations/${r.id}/evidence`)
                          const a = document.createElement('a')
                          a.href = url
                          a.download = r.supporting_doc_filename || 'evidence.pdf'
                          a.click()
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 font-semibold text-slate-700"
                      >
                        <Download className="h-3 w-3" />
                        Evidence
                      </button>
                    )}
                    {['PENDING_ADMIN_APPROVAL', 'REQUESTED'].includes(r.request_status) && (
                      <button
                        type="button"
                        onClick={() => {
                          setRemarks('Commencing Super Admin governance review.')
                          setModal({
                            type: 'under-review',
                            rev: r,
                            title: 'Mark Under Review',
                            description: `Move ${r.request_code} into active Super Admin review.`,
                            variant: 'primary',
                          })
                        }}
                        className="rounded-lg border border-slate-300 px-2.5 py-1 font-semibold text-slate-700"
                      >
                        Review
                      </button>
                    )}
                    {['PENDING_ADMIN_APPROVAL', 'REQUESTED', 'UNDER_REVIEW', 'FAILED'].includes(r.request_status) &&
                      (r.requires_admin_approval || r.is_emergency_admin_action) && (
                        <>
                          <button
                            type="button"
                            onClick={() => {
                              setRemarks('')
                              setModal({
                                type: 'execute',
                                rev: r,
                                title: 'Approve & Execute Emergency On-Chain Revocation',
                                description: `Approve ${r.request_code} for ${r.certificate_code} and broadcast emergencyRevokeCertificate() on-chain.`,
                                variant: 'danger',
                              })
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 font-semibold text-white"
                          >
                            <CheckCircle2 className="h-3 w-3" />
                            Approve &amp; Revoke On-Chain
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setRemarks('')
                              setModal({
                                type: 'reject',
                                rev: r,
                                title: 'Reject Revocation Request',
                                description: `Reject ${r.request_code} with mandatory documented remarks.`,
                                variant: 'danger',
                              })
                            }}
                            className="inline-flex items-center gap-1 rounded-lg border border-rose-300 px-2.5 py-1 font-semibold text-rose-700"
                          >
                            <XCircle className="h-3 w-3" />
                            Reject
                          </button>
                        </>
                      )}
                  </div>
                </div>
                <p className="text-slate-700">
                  Cert: <span className="font-mono font-semibold">{r.certificate_code}</span> &bull; Institution Status At
                  Request: <strong>{r.institution_status_at_request}</strong>
                </p>
                <p className="text-slate-600">Reason: {r.reason}</p>
                {r.blockchain_tx_hash && (
                  <p className="font-mono text-[11px] text-slate-500 break-all">
                    Tx: {r.blockchain_tx_hash}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <ConfirmModal
        open={Boolean(modal)}
        title={modal?.title}
        description={modal?.description}
        variant={modal?.variant || 'primary'}
        confirmLabel={submitting ? 'Executing...' : 'Confirm'}
        onConfirm={handleConfirm}
        onClose={() => setModal(null)}
      >
        <div>
          <label className="block text-xs font-semibold text-slate-700">Governance Remarks / Justification *</label>
          <textarea
            rows={3}
            value={remarks}
            onChange={(e) => setRemarks(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
        </div>
      </ConfirmModal>
    </div>
  )
}
