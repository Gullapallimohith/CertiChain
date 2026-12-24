import { useCallback, useEffect, useState } from 'react'
import { Blocks, RefreshCw, ShieldCheck, AlertTriangle, Eye, CheckCircle2, Ban, Play } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import StatusBadge from '../common/StatusBadge'
import StatCard from '../common/StatCard'
import EmptyState from '../common/EmptyState'
import TransactionDetailsModal from '../blockchain/TransactionDetailsModal'
import api from '../../services/api'
import { submitAdminInstitutionTx } from '../../services/blockchainService'

export default function AdminBlockchainPanel({ institutions = [], onRefreshDashboard, onError, onToast }) {
  const { t } = useTranslation('dashboards')
  const [health, setHealth] = useState(null)
  const [transactions, setTransactions] = useState([])
  const [reconciliations, setReconciliations] = useState([])
  const [selectedTx, setSelectedTx] = useState(null)
  const [busyId, setBusyId] = useState('')

  const loadBlockchainAdmin = useCallback(async () => {
    try {
      const [hRes, txRes, recRes] = await Promise.all([
        api.get('/blockchain/admin/health'),
        api.get('/blockchain/transactions'),
        api.get('/blockchain/admin/reconciliations'),
      ])
      setHealth(hRes.data)
      setTransactions(txRes.data || [])
      setReconciliations(recRes.data || [])
    } catch (err) {
      onError(err.message || 'Could not load blockchain governance telemetry.')
    }
  }, [onError])

  useEffect(() => {
    loadBlockchainAdmin()
  }, [loadBlockchainAdmin])

  const handleInstitutionChainAction = async (inst, action, viaMetaMask = false) => {
    setBusyId(`${inst.id}-${action}`)
    try {
      let txHash = null
      if (viaMetaMask) {
        const { data: cfg } = await api.get('/blockchain/config')
        const res = await submitAdminInstitutionTx({
          contractAddress: cfg.contract_address,
          abi: cfg.abi,
          action,
          institutionWallet: inst.wallet_address,
          expectedChainId: cfg.chain_id,
        })
        txHash = res.txHash
      }

      const { data } = await api.post(`/blockchain/admin/institutions/${inst.id}/${action.toLowerCase()}`, {
        tx_hash: txHash,
        reason: `Super Admin ${action} via blockchain governance console`,
      })
      onToast(`${action} transaction ${data.status} (${data.tx_hash?.slice(0, 14)}...).`)
      await loadBlockchainAdmin()
      await onRefreshDashboard?.()
    } catch (err) {
      onError(err.message || `Blockchain ${action} failed.`)
    } finally {
      setBusyId('')
    }
  }

  const handleRunReconciliation = async () => {
    try {
      const { data } = await api.post('/blockchain/admin/reconcile')
      onToast(data.message)
      await loadBlockchainAdmin()
      await onRefreshDashboard?.()
    } catch (err) {
      onError(err.message || 'Reconciliation scan failed.')
    }
  }

  const handleResolveRec = async (recId, action) => {
    try {
      await api.post(`/blockchain/admin/reconciliations/${recId}/resolve`, {
        action,
        resolution_notes: `Resolved via Super Admin governance action (${action}).`,
      })
      onToast('Reconciliation discrepancy resolved.')
      await loadBlockchainAdmin()
      await onRefreshDashboard?.()
    } catch (err) {
      onError(err.message || 'Could not resolve reconciliation record.')
    }
  }

  const handleMonitorTick = async () => {
    try {
      const { data } = await api.post('/blockchain/admin/monitor-tick')
      onToast(`Monitor tick checked ${data.checked} tx(s): ${data.confirmed} confirmed, ${data.failed} failed.`)
      await loadBlockchainAdmin()
      await onRefreshDashboard?.()
    } catch (err) {
      onError(err.message || 'Monitor sweep failed.')
    }
  }

  const walletInstitutions = institutions.filter((item) => item.institution.wallet_address)

  return (
    <div className="space-y-6">
      {/* Health Stats */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          title="Blockchain Status"
          value={health?.status_label || 'CHECKING'}
          subtitle={`Chain ${health?.actual_chain_id ?? 'N/A'} / Block #${health?.latest_block_number ?? '—'}`}
          icon={Blocks}
          accent={health?.deployment_identity_valid ? 'emerald' : 'amber'}
        />
        <StatCard
          title="Confirmed Txs"
          value={health?.confirmed_transactions ?? 0}
          subtitle={`${health?.pending_transactions ?? 0} pending • ${health?.confirming_transactions ?? 0} confirming`}
          icon={CheckCircle2}
          accent="indigo"
        />
        <StatCard
          title="Failed Txs"
          value={health?.failed_transactions ?? 0}
          icon={Ban}
          accent="rose"
        />
        <StatCard
          title="Open Reconciliations"
          value={health?.open_reconciliations ?? 0}
          subtitle={health?.chain_reset_detected ? 'CHAIN RESET DETECTED' : 'Deployment continuous'}
          icon={AlertTriangle}
          accent={health?.open_reconciliations > 0 ? 'amber' : 'emerald'}
        />
      </div>

      {/* Deployment & Connectivity Summary */}
      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-slate-900">{t('panels.adminChainContinuity')}</h3>
            <p className="text-slate-500">{health?.message}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={handleMonitorTick}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Play className="h-3.5 w-3.5" />
              Run Tx Monitor Tick
            </button>
            <button
              type="button"
              onClick={handleRunReconciliation}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Run Reconciliation Scan
            </button>
          </div>
        </div>
        <div className="grid gap-3 rounded-xl bg-slate-50 p-3.5 sm:grid-cols-3 font-mono text-[11px]">
          <div>
            <span className="text-slate-500 block">Contract Address</span>
            <span className="text-slate-900 break-all">{health?.contract_address || 'N/A'}</span>
          </div>
          <div>
            <span className="text-slate-500 block">Deployment Block Hash</span>
            <span className="text-slate-900 break-all">{health?.deployment_block_hash || 'N/A'}</span>
          </div>
          <div>
            <span className="text-slate-500 block">Admin Governance Signer</span>
            <span className="text-slate-900 break-all">
              {health?.admin_signer_configured ? `${health.admin_signer_address} (Configured)` : 'MetaMask Browser Only'}
            </span>
          </div>
        </div>
      </div>

      {/* Institution Wallet Authorization Table */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-bold text-slate-900">{t('panels.adminChainWallets')}</h3>
          <p className="text-xs text-slate-500">
            PostgreSQL approval and smart-contract authorization remain independent states until confirmed on-chain.
          </p>
        </div>
        {walletInstitutions.length === 0 ? (
          <div className="p-6">
            <EmptyState
              icon={ShieldCheck}
              title="No Institutions Have Linked Wallets Yet"
              description="Once approved institutions verify wallet ownership, they appear here for on-chain authorization."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Institution</th>
                  <th className="px-4 py-3">Verified Wallet</th>
                  <th className="px-4 py-3">DB Trust</th>
                  <th className="px-4 py-3">On-Chain Auth</th>
                  <th className="px-4 py-3 text-right">Blockchain Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {walletInstitutions.map(({ institution: inst }) => (
                  <tr key={inst.id} className="hover:bg-slate-50">
                    <td className="px-4 py-3 font-semibold text-slate-900">{inst.name}</td>
                    <td className="px-4 py-3 font-mono text-slate-700">
                      {inst.wallet_address.slice(0, 10)}...{inst.wallet_address.slice(-6)}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inst.status} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge
                        status={
                          inst.blockchain_suspended
                            ? 'SUSPENDED'
                            : inst.blockchain_authorized
                              ? 'AUTHORIZED'
                              : 'NOT_AUTHORIZED'
                        }
                      />
                    </td>
                    <td className="px-4 py-3 text-right space-x-1.5">
                      {!inst.blockchain_authorized && !inst.blockchain_suspended && inst.status === 'APPROVED' && (
                        <>
                          {health?.admin_signer_configured && (
                            <button
                              type="button"
                              disabled={Boolean(busyId)}
                              onClick={() => handleInstitutionChainAction(inst, 'AUTHORIZE', false)}
                              className="rounded-lg bg-emerald-600 px-2.5 py-1 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                            >
                              Authorize On-Chain
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={Boolean(busyId)}
                            onClick={() => handleInstitutionChainAction(inst, 'AUTHORIZE', true)}
                            className="rounded-lg border border-emerald-300 bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-800 hover:bg-emerald-100"
                          >
                            MetaMask Authorize
                          </button>
                        </>
                      )}
                      {inst.blockchain_authorized && (
                        <button
                          type="button"
                          disabled={Boolean(busyId)}
                          onClick={() =>
                            handleInstitutionChainAction(inst, 'SUSPEND', !health?.admin_signer_configured)
                          }
                          className="rounded-lg bg-orange-600 px-2.5 py-1 font-semibold text-white hover:bg-orange-700"
                        >
                          Suspend Wallet
                        </button>
                      )}
                      {inst.blockchain_suspended && inst.status === 'APPROVED' && (
                        <button
                          type="button"
                          disabled={Boolean(busyId)}
                          onClick={() =>
                            handleInstitutionChainAction(inst, 'REACTIVATE', !health?.admin_signer_configured)
                          }
                          className="rounded-lg bg-indigo-600 px-2.5 py-1 font-semibold text-white hover:bg-indigo-700"
                        >
                          Reactivate Wallet
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Reconciliation Discrepancies */}
      {reconciliations.length > 0 && (
        <div className="rounded-2xl border border-amber-200 bg-white p-5 shadow-xs space-y-3">
          <h3 className="text-sm font-bold text-slate-900">
            Reconciliation Records ({reconciliations.filter((r) => r.status === 'OPEN').length} Open)
          </h3>
          {reconciliations.map((rec) => (
            <div key={rec.id} className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono font-bold text-slate-900">
                  {rec.issue_type} ({rec.entity_type})
                </span>
                <div className="flex gap-1.5">
                  <StatusBadge status={rec.status} />
                </div>
              </div>
              {rec.status === 'OPEN' && (
                <div className="flex flex-wrap gap-2 pt-1">
                  {rec.issue_type === 'REVOKED_ONCHAIN_DRIFT' && (
                    <button
                      type="button"
                      onClick={() => handleResolveRec(rec.id, 'SYNC_REVOCATION_FROM_CHAIN')}
                      className="rounded-lg bg-red-600 px-3 py-1 font-semibold text-white"
                    >
                      Sync Revocation From Chain
                    </button>
                  )}
                  {rec.issue_type === 'MISSING_ONCHAIN_RECORD' && (
                    <button
                      type="button"
                      onClick={() => handleResolveRec(rec.id, 'REQUEUE_FOR_REGISTRATION')}
                      className="rounded-lg bg-amber-600 px-3 py-1 font-semibold text-white"
                    >
                      Re-Queue Certificate for Registration
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => handleResolveRec(rec.id, 'MARK_RESOLVED')}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1 font-semibold text-slate-800"
                  >
                    Mark Resolved
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Global Transaction Monitor Table */}
      <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
        <div className="border-b border-slate-100 px-5 py-4">
          <h3 className="text-sm font-bold text-slate-900">{t('panels.adminChainMonitor')}</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Tx Hash</th>
                <th className="px-4 py-3">Block / Gas</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {transactions.map((tx) => (
                <tr key={tx.id} className="hover:bg-slate-50">
                  <td className="px-4 py-3 font-semibold text-slate-900">{tx.transaction_type}</td>
                  <td className="px-4 py-3 font-mono text-indigo-700">
                    {tx.tx_hash ? `${tx.tx_hash.slice(0, 14)}...` : '—'}
                  </td>
                  <td className="px-4 py-3">
                    {tx.block_number != null ? `#${tx.block_number} (${tx.gas_used ?? 0} gas)` : 'Pending'}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={tx.status} />
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      type="button"
                      onClick={() => setSelectedTx(tx)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 font-semibold text-slate-700"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <TransactionDetailsModal
        tx={selectedTx}
        explorerBaseUrl={health?.block_explorer_base_url || ''}
        onClose={() => setSelectedTx(null)}
      />
    </div>
  )
}
