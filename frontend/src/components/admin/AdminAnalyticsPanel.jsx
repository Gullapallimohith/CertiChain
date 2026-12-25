import { useCallback, useEffect, useState } from 'react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts'
import { Building2, Users, Blocks, ShieldAlert, Download, RefreshCw, BarChart3 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useTheme } from '../../context/ThemeContext'
import StatCard from '../common/StatCard'
import StatusBadge from '../common/StatusBadge'

const COLORS = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444']

const ADMIN_EXPORTS = [
  { id: 'institutions', label: 'Institution Status Report' },
  { id: 'platform_certificates', label: 'Platform Certificate Statistics' },
  { id: 'blockchain_transactions', label: 'Blockchain Transaction Report' },
  { id: 'revocation_governance', label: 'Revocation Governance Report' },
  { id: 'legacy_verifications', label: 'Legacy Verification Report' },
  { id: 'audit_summary', label: 'Platform Audit Summary' },
]

export default function AdminAnalyticsPanel() {
  const { t } = useTranslation('dashboards')
  const { resolvedTheme } = useTheme()
  const isDark = resolvedTheme === 'dark'
  const gridColor = isDark ? '#334155' : '#e2e8f0'
  const tickStyle = { fontSize: 11, fill: isDark ? '#cbd5e1' : '#475569' }
  const tooltipStyle = {
    backgroundColor: isDark ? '#1e293b' : '#ffffff',
    borderColor: isDark ? '#475569' : '#cbd5e1',
    color: isDark ? '#f8fafc' : '#0f172a',
    borderRadius: '0.75rem',
    fontSize: '12px',
  }
  const legendStyle = { fontSize: 11, color: isDark ? '#cbd5e1' : '#334155' }
  const [data, setData] = useState(null)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [certType, setCertType] = useState('')
  const [networkName, setNetworkName] = useState('')
  const [reportType, setReportType] = useState('platform_certificates')
  const [reportFmt, setReportFmt] = useState('csv')
  const [loading, setLoading] = useState(true)
  const [exporting, setExporting] = useState(false)
  const [error, setError] = useState('')

  const loadAnalytics = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const params = {}
      if (dateFrom) params.date_from = dateFrom
      if (dateTo) params.date_to = dateTo
      if (certType) params.certificate_type = certType
      if (networkName.trim()) params.network_name = networkName.trim()
      const res = await api.get('/analytics/admin', { params })
      setData(res.data)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load Super Admin platform analytics.')
    } finally {
      setLoading(false)
    }
  }, [certType, dateFrom, dateTo, networkName])

  useEffect(() => {
    loadAnalytics()
  }, [loadAnalytics])

  const handleExport = async () => {
    setExporting(true)
    try {
      const params = new URLSearchParams({ fmt: reportFmt })
      if (dateFrom) params.set('date_from', dateFrom)
      if (dateTo) params.set('date_to', dateTo)
      const url = await fetchProtectedBlobUrl(`/analytics/reports/admin/${reportType}?${params.toString()}`)
      const a = document.createElement('a')
      a.href = url
      a.download = `certichain_platform_${reportType}.${reportFmt}`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1500)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Admin report export failed.')
    } finally {
      setExporting(false)
    }
  }

  if (loading && !data) {
    return <div className="h-48 animate-pulse rounded-2xl bg-slate-200/70" />
  }

  const k = data?.kpis || {}

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">{error}</div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap gap-3">
          <label className="text-[11px] font-semibold text-slate-600">
            From
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </label>
          <label className="text-[11px] font-semibold text-slate-600">
            To
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </label>
          <label className="text-[11px] font-semibold text-slate-600">
            Certificate Type
            <select
              value={certType}
              onChange={(e) => setCertType(e.target.value)}
              className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All Types</option>
              <option value="DEGREE">DEGREE</option>
              <option value="DIPLOMA">DIPLOMA</option>
              <option value="INTERNSHIP">INTERNSHIP</option>
              <option value="COURSE_COMPLETION">COURSE COMPLETION</option>
            </select>
          </label>
          <label className="text-[11px] font-semibold text-slate-600">
            Network
            <input
              type="text"
              value={networkName}
              onChange={(e) => setNetworkName(e.target.value)}
              placeholder="e.g., docker"
              className="mt-1 block w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </label>
        </div>
        <button
          type="button"
          onClick={loadAnalytics}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Apply Filters
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          title="Institutions"
          value={k.total_institutions ?? 0}
          subtitle={`${k.approved_institutions ?? 0} approved • ${k.suspended_institutions ?? 0} suspended`}
          icon={Building2}
          accent="indigo"
        />
        <StatCard
          title="Certificates & Batches"
          value={k.total_generated_certificates ?? 0}
          subtitle={`${k.total_blockchain_registered ?? 0} on-chain • ${k.total_bulk_batches ?? 0} batches`}
          icon={Blocks}
          accent="emerald"
        />
        <StatCard
          title="Tx Success Rate"
          value={`${k.blockchain_tx_success_rate_pct ?? 0}%`}
          subtitle={`${k.failed_transactions ?? 0} failed tx • ${k.reconciliation_required_records ?? 0} open reconcile`}
          icon={BarChart3}
          accent="sky"
        />
        <StatCard
          title="Revoked, Replaced & Legacy"
          value={k.total_revoked_certificates ?? 0}
          subtitle={`${k.total_replacement_certificates ?? 0} replacements • ${k.total_legacy_requests ?? 0} legacy`}
          icon={ShieldAlert}
          accent="rose"
        />
      </div>

      <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-bold text-slate-900">{t('panels.adminAnalyticsReports')}</h3>
          <p className="text-xs text-slate-600">Sanitized multi-format exports without exposing raw student PII.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
          >
            {ADMIN_EXPORTS.map((o) => (
              <option key={o.id} value={o.id}>
                {o.label}
              </option>
            ))}
          </select>
          <select
            value={reportFmt}
            onChange={(e) => setReportFmt(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-semibold uppercase"
          >
            <option value="csv">CSV</option>
            <option value="xlsx">Excel (.xlsx)</option>
            <option value="pdf">PDF Summary</option>
          </select>
          <button
            type="button"
            disabled={exporting}
            onClick={handleExport}
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <Download className="h-3.5 w-3.5" />
            {exporting ? 'Exporting...' : 'Export'}
          </button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.adminAnalyticsMonthly')}</h3>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.charts?.monthly_issuance || []}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="month" tick={tickStyle} stroke={gridColor} />
                <YAxis allowDecimals={false} tick={tickStyle} stroke={gridColor} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={legendStyle} />
                <Bar dataKey="generated" name={t('panels.chartLabels.generated')} fill="#6366f1" />
                <Bar dataKey="blockchain_registered" name={t('panels.chartLabels.onChain')} fill="#10b981" />
                <Bar dataKey="revoked" name={t('panels.chartLabels.revoked')} fill="#ef4444" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
          <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.adminAnalyticsTypes')}</h3>
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data?.charts?.by_certificate_type || []} dataKey="count" nameKey="certificate_type" outerRadius={80} label>
                  {(data?.charts?.by_certificate_type || []).map((entry, idx) => (
                    <Cell key={entry.certificate_type} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={legendStyle} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
        <h3 className="text-sm font-bold text-slate-900">{t('panels.adminAnalyticsInstCompare')}</h3>
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
            <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
              <tr>
                <th className="px-3 py-2.5">Institution</th>
                <th className="px-3 py-2.5">Status</th>
                <th className="px-3 py-2.5">Students</th>
                <th className="px-3 py-2.5">Generated</th>
                <th className="px-3 py-2.5">On-Chain</th>
                <th className="px-3 py-2.5">Revoked</th>
                <th className="px-3 py-2.5">Legacy</th>
                <th className="px-3 py-2.5">Batches</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {(data?.institution_comparisons || []).map((r) => (
                <tr key={r.institution_id}>
                  <td className="px-3 py-2.5 font-semibold text-slate-900">{r.institution_name}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge status={r.status} />
                  </td>
                  <td className="px-3 py-2.5">{r.students}</td>
                  <td className="px-3 py-2.5">{r.generated_certificates}</td>
                  <td className="px-3 py-2.5 text-emerald-700 font-semibold">{r.blockchain_registered}</td>
                  <td className="px-3 py-2.5 text-rose-700">{r.revoked}</td>
                  <td className="px-3 py-2.5">{r.legacy_requests}</td>
                  <td className="px-3 py-2.5">{r.bulk_batches}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
