import { useCallback, useEffect, useState } from 'react'
import { FileUp, Clock, CheckCircle2, XCircle, Blocks, AlertTriangle, ShieldCheck, RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import StatCard from '../common/StatCard'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'

export default function AdminLegacyMonitorPanel() {
  const { t } = useTranslation('dashboards')
  const [monitor, setMonitor] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  const loadMonitor = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get('/legacy/admin/monitor')
      setMonitor(data)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load legacy monitoring analytics.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadMonitor()
  }, [loadMonitor])

  if (loading && !monitor) {
    return (
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="h-28 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="h-28 animate-pulse rounded-2xl bg-slate-200/70" />
        <div className="h-28 animate-pulse rounded-2xl bg-slate-200/70" />
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-start gap-3">
          <ShieldCheck className="mt-0.5 h-5 w-5 text-indigo-600 shrink-0" />
          <div>
            <h2 className="text-base font-bold text-slate-900">{t('panels.adminLegacyTitle')}</h2>
            <p className="text-xs text-slate-500">
              Platform-wide monitoring of pre-CertiChain credential validations. Super Admins observe audit trails and
              suspicious hash alerts without bypassing institutional verification or modifying PDF hashes.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={loadMonitor}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">{error}</div>
      )}

      {monitor && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard title="Total Legacy Submissions" value={monitor.total_submissions} icon={FileUp} accent="indigo" />
            <StatCard
              title="Pending Institutional Review"
              value={monitor.pending_reviews}
              subtitle={`${monitor.under_review} under review \u2022 ${monitor.additional_info_required} awaiting info`}
              icon={Clock}
              accent="amber"
            />
            <StatCard
              title="Institution Verified"
              value={monitor.institution_verified}
              subtitle={`${monitor.blockchain_registered} anchored on-chain`}
              icon={CheckCircle2}
              accent="emerald"
            />
            <StatCard
              title="Rejected / Alerts"
              value={monitor.rejected}
              subtitle={`${monitor.suspicious_count} suspicious \u2022 ${monitor.failed_transactions} failed tx`}
              icon={AlertTriangle}
              accent="rose"
            />
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">{t('panels.adminLegacyBreakdown')}</h3>
            {monitor.institution_breakdown.length === 0 ? (
              <EmptyState
                icon={Blocks}
                title="No Institution Legacy Activity Yet"
                description="Statistics appear once institutions receive legacy verification requests."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                  <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Institution</th>
                      <th className="px-4 py-3">Trust Status</th>
                      <th className="px-4 py-3">Total</th>
                      <th className="px-4 py-3">Pending</th>
                      <th className="px-4 py-3">Approved</th>
                      <th className="px-4 py-3">On-Chain</th>
                      <th className="px-4 py-3">Rejected</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {monitor.institution_breakdown.map((row) => (
                      <tr key={row.institution_id}>
                        <td className="px-4 py-3 font-semibold text-slate-900">{row.institution_name}</td>
                        <td className="px-4 py-3">
                          <StatusBadge status={row.institution_status} />
                        </td>
                        <td className="px-4 py-3">{row.total_submissions}</td>
                        <td className="px-4 py-3">{row.pending_reviews}</td>
                        <td className="px-4 py-3 font-semibold text-sky-700">{row.approved_total}</td>
                        <td className="px-4 py-3 font-semibold text-emerald-700">{row.blockchain_registered}</td>
                        <td className="px-4 py-3 text-rose-700">{row.rejected}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">{t('panels.adminLegacyDuplicates')}</h3>
            {monitor.suspicious_requests.length === 0 ? (
              <p className="text-xs text-slate-500">No suspicious duplicate-hash legacy submissions detected.</p>
            ) : (
              <div className="space-y-2.5">
                {monitor.suspicious_requests.map((s) => (
                  <div
                    key={s.id}
                    className="rounded-xl border border-rose-200 bg-rose-50/70 p-3.5 text-xs text-rose-950"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-bold">{s.request_code}</span>
                      <StatusBadge status={s.status} />
                    </div>
                    <p className="mt-1 font-semibold">{s.suspicious_reason}</p>
                    <p className="text-[11px] opacity-90">
                      Target: {s.target_institution_name} &bull; Claimed Student: {s.claimed_student_name} (
                      {s.claimed_registration_number})
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
            <h3 className="text-sm font-bold text-slate-900">{t('panels.adminLegacyAudit')}</h3>
            {monitor.recent_audit_logs.length === 0 ? (
              <p className="text-xs text-slate-500">No legacy audit events recorded yet.</p>
            ) : (
              <div className="space-y-2 max-h-80 overflow-y-auto">
                {monitor.recent_audit_logs.map((log) => (
                  <div key={log.id} className="rounded-xl border border-slate-100 bg-slate-50 p-3 text-xs">
                    <div className="flex flex-wrap justify-between gap-2">
                      <span className="font-semibold text-slate-900">
                        {log.action} ({log.previous_status || 'NEW'} &rarr; {log.new_status})
                      </span>
                      <span className="text-slate-400">{new Date(log.created_at).toLocaleString()}</span>
                    </div>
                    <p className="text-[11px] text-slate-600">
                      Actor: {log.actor_name || 'System'} ({log.actor_role || 'SYSTEM'})
                      {log.remarks ? ` \u2022 ${log.remarks}` : ''}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
