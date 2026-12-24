import { useCallback, useEffect, useState } from 'react'
import { ShieldAlert, Ban, RefreshCw, CheckCircle2, FileWarning } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import { submitRevokeCertificateTx } from '../../services/blockchainService'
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

export default function InstitutionRevocationPanel({ institution, onUpdated }) {
  const { t } = useTranslation('dashboards')
  const [certs, setCerts] = useState([])
  const [revocations, setRevocations] = useState([])
  const [selectedCertId, setSelectedCertId] = useState('')
  const [reasonCode, setReasonCode] = useState('INCORRECT_INFORMATION')
  const [reason, setReason] = useState('')
  const [evidenceNotes, setEvidenceNotes] = useState('')
  const [confirmOpen, setConfirmOpen] = useState(false)

  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const isSuspended = institution?.status === 'SUSPENDED'
  const canDirectSign =
    institution?.status === 'APPROVED' &&
    institution?.can_issue_certificates &&
    institution?.wallet_verified &&
    institution?.blockchain_authorized

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [certRes, revRes] = await Promise.all([
        api.get('/certificates/manage', {
          params: { page: 1, page_size: 100, status: 'BLOCKCHAIN_REGISTERED' },
        }),
        api.get('/revocations'),
      ])
      const certList = Array.isArray(certRes.data) ? certRes.data : certRes.data?.items || []
      const anchoredCerts = certList.filter(
        (c) => (c.on_chain_anchored || c.status === 'BLOCKCHAIN_REGISTERED') && c.status !== 'REVOKED',
      )
      setCerts(anchoredCerts)
      setRevocations(revRes.data || [])
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load revocation governance records.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleSubmitRequest = async () => {
    if (!selectedCertId || reason.trim().length < 5) {
      setError('Select a registered certificate and provide a clear revocation reason (min 5 chars).')
      setConfirmOpen(false)
      return
    }
    setSubmitting(true)
    setError('')
    setToast('')
    try {
      const { data: rev } = await api.post('/revocations', {
        certificate_id: selectedCertId,
        reason_code: reasonCode,
        reason: reason.trim(),
        evidence_notes: evidenceNotes.trim() || null,
      })
      setConfirmOpen(false)
      setReason('')
      setEvidenceNotes('')
      setSelectedCertId('')

      if (isSuspended || rev.requires_admin_approval) {
        setToast(`Revocation request ${rev.request_code} submitted for Super Admin emergency governance review.`)
      } else {
        setToast(`Revocation request ${rev.request_code} created. Click Sign & Execute Revoke Tx below to confirm on-chain.`)
      }
      await loadData()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Could not create revocation request.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleSignAndRevoke = async (rev) => {
    setError('')
    setToast('')
    setSubmitting(true)
    try {
      const { data: prep } = await api.post(`/revocations/${rev.id}/prepare-tx`)
      const { txHash, senderWallet } = await submitRevokeCertificateTx({
        contractAddress: prep.contract_address,
        abi: prep.abi,
        certificateIdBytes32: prep.on_chain_certificate_id,
        reasonCodeUint8: prep.reason_code_uint8,
        expectedChainId: prep.chain_id,
        expectedSender: prep.expected_sender_wallet,
      })
      const { data: txRow } = await api.post(`/revocations/${rev.id}/submit-tx`, {
        tx_hash: txHash,
        sender_wallet: senderWallet,
      })
      setToast(
        txRow.status === 'CONFIRMED'
          ? `Revocation of ${prep.certificate_code} confirmed on-chain (tx: ${txHash.slice(0, 18)}...).`
          : `Revocation tx submitted (${txRow.status}).`,
      )
      await loadData()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'On-chain revocation failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-6">
      {isSuspended && (
        <div className="flex items-start gap-3 rounded-2xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-950">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-orange-700" />
          <div>
            <p className="font-bold">Suspended Institution Revocation Governance</p>
            <p className="mt-0.5">
              Direct on-chain revocation is disabled while suspended. Submit a documented revocation request below for
              Super Admin review and authorized emergency revocation. Previously issued certificates remain valid unless
              individually revoked.
            </p>
          </div>
        </div>
      )}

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

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-slate-900">{t('panels.instRevInitiate')}</h3>
            <p className="text-xs text-slate-500">
              Detailed internal reasons stay private in PostgreSQL; only numeric category codes go on-chain.
            </p>
          </div>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-semibold text-slate-700">Blockchain-Registered Certificate *</label>
            <select
              value={selectedCertId}
              onChange={(e) => setSelectedCertId(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
            >
              <option value="">Select certificate...</option>
              {certs.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.certificate_code} &mdash; {c.student_name} ({c.credential_origin})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700">On-Chain Reason Category *</label>
            <select
              value={reasonCode}
              onChange={(e) => setReasonCode(e.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
            >
              {REASON_CODES.map((rc) => (
                <option key={rc.value} value={rc.value}>
                  {rc.label}
                </option>
              ))}
            </select>
          </div>
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700">Private Governance Reason *</label>
          <textarea
            rows={2}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder="Mandatory internal justification (never exposed on public verification pages)..."
            className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
        </div>
        <div>
          <label className="block text-xs font-semibold text-slate-700">Supporting Evidence Notes (Optional)</label>
          <input
            type="text"
            value={evidenceNotes}
            onChange={(e) => setEvidenceNotes(e.target.value)}
            placeholder="Registrar memo reference..."
            className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
          />
        </div>
        <button
          type="button"
          onClick={() => setConfirmOpen(true)}
          disabled={!selectedCertId || reason.trim().length < 5}
          className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
        >
          <Ban className="h-3.5 w-3.5" />
          {isSuspended ? 'Submit Governance Revocation Request' : 'Initiate Certificate Revocation'}
        </button>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-bold text-slate-900">{t('panels.instRevList')}</h3>
          <button
            type="button"
            onClick={loadData}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {loading ? (
          <div className="p-6 text-xs text-slate-500">Loading revocation governance history...</div>
        ) : revocations.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={FileWarning}
              title="No Revocation Requests"
              description="Revocation requests submitted by your institution appear here."
            />
          </div>
        ) : (
          <div className="divide-y divide-slate-100">
            {revocations.map((r) => (
              <div key={r.id} className="p-5 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-bold text-indigo-700">{r.request_code || r.certificate_code}</span>
                    <StatusBadge status={r.request_status} />
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                      {r.reason_category_label}
                    </span>
                  </div>
                  {['AWAITING_SIGNATURE', 'FAILED'].includes(r.request_status) && !r.requires_admin_approval && (
                    <button
                      type="button"
                      disabled={!canDirectSign || submitting}
                      onClick={() => handleSignAndRevoke(r)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-700 disabled:opacity-50"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {submitting ? 'Signing...' : 'Sign & Execute Revoke Tx'}
                    </button>
                  )}
                </div>
                <p className="text-slate-700">
                  Certificate: <span className="font-mono font-semibold">{r.certificate_code}</span> &bull; Origin:{' '}
                  {r.credential_origin}
                </p>
                <p className="text-slate-600">Private Reason: {r.reason}</p>
                {r.blockchain_tx_hash && (
                  <p className="font-mono text-[11px] text-slate-500 break-all">
                    Tx: {r.blockchain_tx_hash} (Block #{r.blockchain_block_number || 'Pending'})
                  </p>
                )}
              </div>
            ))}
          </div>
        )}
      </div>

      <ConfirmModal
        open={confirmOpen}
        title="Confirm Irreversible Certificate Revocation Request"
        description={
          isSuspended
            ? 'Your institution is suspended. This request will be sent to Super Admin for emergency governance review.'
            : 'Once confirmed on the CertificateRegistry smart contract, certificate revocation is permanent and irreversible.'
        }
        variant="danger"
        confirmLabel={submitting ? 'Submitting...' : 'Confirm'}
        onConfirm={handleSubmitRequest}
        onClose={() => setConfirmOpen(false)}
      />
    </div>
  )
}
