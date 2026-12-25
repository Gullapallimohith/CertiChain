import { useCallback, useEffect, useState } from 'react'
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts'
import { Users, Award, Blocks, Ban, Download, RefreshCw, BarChart3, Clock } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useTheme } from '../../context/ThemeContext'
import StatCard from '../common/StatCard'
import EmptyState from '../common/EmptyState'

const PIE_COLORS = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6']

const EXPORT_OPTIONS = [
  { id: 'students', label: 'Student Directory Report' },
  { id: 'certificates', label: 'Certificate Issuance Report' },
  { id: 'bulk_batches', label: 'Bulk Issuance Summary' },
  { id: 'blockchain_transactions', label: 'Blockchain Registration Report' },
  { id: 'revocations', label: 'Revocation Report' },
  { id: 'legacy_verifications', label: 'Legacy Verification Report' },
  { id: 'monthly_analytics', label: 'Monthly Analytics Report' },
]

export default function InstitutionAnalyticsPanel() {
  const { t } = useTranslation('dashboards')
  const { resolvedTheme } = useTheme()
  const isDark = resolvedTheme === 'dark'
  const gridColor = isDark ? '#334155' : '#e2e8f0'
  const tickStyle = { fontSize: 11, fill: isDark ? '#cbd5e1' : '#475569' }
  const smallTickStyle = { fontSize: 10, fill: isDark ? '#cbd5e1' : '#475569' }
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
  const [department, setDepartment] = useState('')
  const [certType, setCertType] = useState('')
  const [reportType, setReportType] = useState('certificates')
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
      if (department.trim()) params.department = department.trim()
      if (certType) params.certificate_type = certType
      const res = await api.get('/analytics/institution', { params })
      setData(res.data)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load institutional analytics.')
    } finally {
      setLoading(false)
    }
  }, [certType, dateFrom, dateTo, department])

  useEffect(() => {
    loadAnalytics()
  }, [loadAnalytics])

  const handleExport = async () => {
    setExporting(true)
    setError('')
    try {
      const params = new URLSearchParams({ fmt: reportFmt })
      if (dateFrom) params.set('date_from', dateFrom)
      if (dateTo) params.set('date_to', dateTo)
      const url = await fetchProtectedBlobUrl(`/analytics/reports/institution/${reportType}?${params.toString()}`)
      const a = document.createElement('a')
      a.href = url
      a.download = `institution_${reportType}.${reportFmt}`
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1500)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Report export failed.')
    } finally {
      setExporting(false)
    }
  }

  if (loading && !data) {
    return <div className="h-48 animate-pulse rounded-2xl bg-slate-200/70" />
  }

  const k = data?.kpis || {}
  const c = data?.charts || {}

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
            Department
            <input
              type="text"
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              placeholder="All departments"
              className="mt-1 block rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
            />
          </label>
          <label className="text-[11px] font-semibold text-slate-600">
            Type
            <select
              value={certType}
              onChange={(e) => setCertType(e.target.value)}
              className="mt-1 block rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
            >
              <option value="">All Types</option>
              <option value="DEGREE">DEGREE</option>
              <option value="PROVISIONAL">PROVISIONAL</option>
              <option value="COURSE_COMPLETION">COURSE COMPLETION</option>
              <option value="DIPLOMA">DIPLOMA</option>
              <option value="INTERNSHIP">INTERNSHIP</option>
              <option value="ACHIEVEMENT">ACHIEVEMENT</option>
            </select>
          </label>
        </div>

        <button
          type="button"
          onClick={loadAnalytics}
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Apply Filters
        </button>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard title="Total Students" value={k.total_students ?? 0} icon={Users} accent="indigo" />
        <StatCard
          title="Blockchain Registered"
          value={k.blockchain_registered_certificates ?? 0}
          subtitle={`${k.total_generated_certificates ?? 0} generated • ${k.pending_blockchain_certificates ?? 0} pending`}
          icon={Blocks}
          accent="emerald"
        />
        <StatCard
          title="Revoked & Replaced"
          value={k.revoked_certificates ?? 0}
          subtitle={`${k.replacement_certificates ?? 0} replacements • ${k.failed_blockchain_transactions ?? 0} failed tx`}
          icon={Ban}
          accent="rose"
        />
        <StatCard
          title="Legacy & Bulk Rates"
          value={`${k.bulk_success_rate_pct ?? 0}%`}
          subtitle={`Bulk (${k.bulk_batches_total ?? 0} batches) • Legacy approval: ${k.legacy_approval_rate_pct ?? 0}%`}
          icon={Clock}
          accent="sky"
        />
      </div>

      <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-bold text-slate-900">{t('panels.instAnalyticsReports')}</h3>
          <p className="text-xs text-slate-600">
            CSV and Excel exports include formula-injection sanitization and audit logging.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-medium"
          >
            {EXPORT_OPTIONS.map((o) => (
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
            className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            <Download className="h-3.5 w-3.5" />
            {exporting ? 'Exporting...' : 'Export Report'}
          </button>
        </div>
      </div>

      {(!c.monthly_issuance || c.monthly_issuance.length === 0) &&
      (!c.by_department || c.by_department.length === 0) ? (
        <EmptyState
          icon={BarChart3}
          title="No Analytics Activity Matching Filters"
          description="Generate certificates, submit legacy validations, or clear filters to populate institutional charts."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.instAnalyticsMonthly')}</h3>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={c.monthly_issuance || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis dataKey="month" tick={tickStyle} stroke={gridColor} />
                  <YAxis allowDecimals={false} tick={tickStyle} stroke={gridColor} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={legendStyle} />
                  <Bar dataKey="generated" name={t('panels.chartLabels.generated')} fill="#6366f1" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="blockchain_registered" name={t('panels.chartLabels.onChain')} fill="#10b981" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="revoked" name={t('panels.chartLabels.revoked')} fill="#ef4444" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.instAnalyticsDept')}</h3>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={c.by_department || []} dataKey="count" nameKey="department" outerRadius={85} label>
                    {(c.by_department || []).map((entry, idx) => (
                      <Cell key={entry.department} fill={PIE_COLORS[idx % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={legendStyle} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.instAnalyticsChain')}</h3>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={c.blockchain_trends || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis dataKey="month" tick={tickStyle} stroke={gridColor} />
                  <YAxis allowDecimals={false} tick={tickStyle} stroke={gridColor} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={legendStyle} />
                  <Line type="monotone" dataKey="confirmed" name={t('panels.chartLabels.confirmed')} stroke="#10b981" strokeWidth={2} />
                  <Line type="monotone" dataKey="failed" name={t('panels.chartLabels.failed')} stroke="#ef4444" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs dark:border-slate-700/80 dark:bg-[#162033]">
            <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100 mb-3">{t('panels.instAnalyticsBatch')}</h3>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={c.batch_performance || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                  <XAxis dataKey="batch_code" tick={smallTickStyle} stroke={gridColor} />
                  <YAxis allowDecimals={false} tick={tickStyle} stroke={gridColor} />
                  <Tooltip contentStyle={tooltipStyle} />
                  <Legend wrapperStyle={legendStyle} />
                  <Bar dataKey="successful" name={t('panels.chartLabels.succeeded')} fill="#10b981" />
                  <Bar dataKey="failed" name={t('panels.chartLabels.failed')} fill="#ef4444" />
                  <Bar dataKey="skipped" name={t('panels.chartLabels.skipped')} fill="#f59e0b" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
