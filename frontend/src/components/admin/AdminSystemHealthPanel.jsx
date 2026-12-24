import { useCallback, useEffect, useState } from 'react'
import { Activity, Database, HardDrive, Mail, RefreshCw, ShieldAlert, Blocks, Cpu } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'

export default function AdminSystemHealthPanel() {
  const { t } = useTranslation('dashboards')
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [flushing, setFlushing] = useState(false)
  const [toast, setToast] = useState('')

  const loadHealth = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get('/admin/system-health')
      setHealth(data)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Unable to retrieve administrative system health.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadHealth()
  }, [loadHealth])

  const handleFlushEmails = async () => {
    setFlushing(true)
    setToast('')
    try {
      const { data } = await api.post('/admin/system-health/process-email-queue')
      setToast(`Processed ${data.processed} queued email delivery job(s).`)
      await loadHealth()
    } catch (err) {
      setError(err.message || 'Failed to flush email queue.')
    } finally {
      setFlushing(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
            <Activity className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-slate-900">{t('panels.adminHealthTitle')}</h2>
            <p className="text-xs text-slate-500">
              Live telemetry across PostgreSQL, ClamAV malware scanner, SMTP/Mailpit queue, storage, and Ethereum RPC.
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={loadHealth}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh Telemetry
        </button>
      </div>

      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">{error}</div>}
      {toast && <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">{toast}</div>}

      {health && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <Database className="h-4 w-4 text-indigo-600" />
                  PostgreSQL Pool
                </span>
                <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${health.database?.connected ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                  {health.database?.connected ? 'CONNECTED' : 'DOWN'}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Pool Size: <strong>{health.database?.pool_size ?? '-'}</strong> &bull; Checked Out:{' '}
                <strong>{health.database?.checked_out ?? '-'}</strong>
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <ShieldAlert className="h-4 w-4 text-emerald-600" />
                  ClamAV Malware Scanner
                </span>
                <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${health.malware_scanner?.reachable ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>
                  {health.malware_scanner?.status}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Clean: <strong>{health.scan_counts?.clean || 0}</strong> &bull; Quarantined:{' '}
                <strong className="text-rose-700">{health.scan_counts?.quarantined || 0}</strong> &bull; Unavailable:{' '}
                <strong>{health.scan_counts?.unavailable || 0}</strong>
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <Mail className="h-4 w-4 text-sky-600" />
                  SMTP Delivery Service
                </span>
                <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${health.email_service?.reachable ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>
                  {health.email_service?.status}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Sent: <strong>{health.email_counts?.sent || 0}</strong> &bull; Queued:{' '}
                <strong>{health.email_counts?.queued || 0}</strong> &bull; Failed:{' '}
                <strong className="text-rose-700">{health.email_counts?.failed || 0}</strong>
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <Blocks className="h-4 w-4 text-violet-600" />
                  Blockchain Node ({health.blockchain?.network_name})
                </span>
                <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${health.blockchain?.status_label === 'HEALTHY' ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'}`}>
                  {health.blockchain?.status_label}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Block: <strong>#{health.blockchain?.latest_block_number ?? '-'}</strong> &bull; Pending Tx:{' '}
                <strong>{health.blockchain?.pending_transactions || 0}</strong>
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <HardDrive className="h-4 w-4 text-slate-700" />
                  Private Storage Volume
                </span>
                <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700">
                  {health.storage?.writable ? 'WRITABLE' : 'READ-ONLY'}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Free: <strong>{health.storage?.free_gb} GB</strong> &bull; Disk Used:{' '}
                <strong>{health.storage?.used_pct}%</strong>
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-2">
              <div className="flex items-center justify-between">
                <span className="flex items-center gap-2 text-xs font-bold text-slate-800">
                  <Cpu className="h-4 w-4 text-indigo-600" />
                  Persistent Batch Worker
                </span>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-[11px] font-semibold text-slate-700">
                  {health.environment}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Queued: <strong>{health.batch_worker?.queued || 0}</strong> &bull; Processing:{' '}
                <strong>{health.batch_worker?.processing || 0}</strong> &bull; Failed:{' '}
                <strong>{health.batch_worker?.failed || 0}</strong>
              </p>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-sm font-bold text-slate-900">{t('panels.adminHealthEmailQueue')}</h3>
              <button
                type="button"
                disabled={flushing}
                onClick={handleFlushEmails}
                className="rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {flushing ? 'Processing...' : 'Flush Queued Emails'}
              </button>
            </div>
            {!health.recent_emails?.length ? (
              <p className="text-xs text-slate-500">No email deliveries recorded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 text-left text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Recipient</th>
                      <th className="px-3 py-2">Template</th>
                      <th className="px-3 py-2">Subject</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2">Attempts</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {health.recent_emails.map((em) => (
                      <tr key={em.id}>
                        <td className="px-3 py-2 font-mono text-slate-700">{em.recipient_email}</td>
                        <td className="px-3 py-2 text-slate-600">{em.template_name}</td>
                        <td className="px-3 py-2 text-slate-800">{em.subject}</td>
                        <td className="px-3 py-2 font-semibold">{em.status}</td>
                        <td className="px-3 py-2 text-slate-600">{em.attempts}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
