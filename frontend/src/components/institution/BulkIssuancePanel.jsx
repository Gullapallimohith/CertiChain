import { useCallback, useEffect, useState } from 'react'
import {
  FileSpreadsheet,
  Users,
  CheckCircle2,
  Download,
  RefreshCw,
  Blocks,
  RotateCcw,
  Ban,
  Eye,
  ShieldAlert,
  Archive,
  Play,
  Upload,
} from 'lucide-react'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useTranslation } from 'react-i18next'
import { submitRegisterCertificateTx } from '../../services/blockchainService'
import StatCard from '../common/StatCard'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'

const CERT_TYPES = [
  'DEGREE',
  'PROVISIONAL',
  'COURSE_COMPLETION',
  'DIPLOMA',
  'INTERNSHIP',
  'PARTICIPATION',
  'ACHIEVEMENT',
  'ACADEMIC_TRANSCRIPT',
  'CUSTOM',
]

const TEMPLATES = [
  { id: 'classic_university', name: 'Classic University' },
  { id: 'modern_academic', name: 'Modern Academic' },
  { id: 'premium_gold', name: 'Premium Gold Border' },
  { id: 'minimal_professional', name: 'Minimal Professional' },
  { id: 'achievement_award', name: 'Achievement & Participation' },
]

export default function BulkIssuancePanel({ institution, onUpdated }) {
  const { t } = useTranslation('dashboards')
  const [subTab, setSubTab] = useState('wizard')
  const [step, setStep] = useState(1)
  const [sourceMode, setSourceMode] = useState('DIRECTORY')

  const [students, setStudents] = useState([])
  const [selectedIds, setSelectedIds] = useState([])
  const [filterDept, setFilterDept] = useState('')
  const [filterYear, setFilterYear] = useState('')

  const [spreadsheetPreview, setSpreadsheetPreview] = useState(null)
  const [editableRows, setEditableRows] = useState([])
  const [createUnmatched, setCreateUnmatched] = useState(false)

  const [config, setConfig] = useState({
    certificate_type: 'DEGREE',
    template_id: 'classic_university',
    orientation: 'landscape',
    accent_color: '#312E81',
    certificate_title: 'Bachelor of Technology Credential',
    degree_or_course_override: '',
    issue_date: new Date().toISOString().slice(0, 10),
    signatory_name: 'Dr. Academic Registrar',
    signatory_designation: 'Controller of Examinations',
    achievement_details: '',
  })

  const [samplePdfUrl, setSamplePdfUrl] = useState('')
  const [batches, setBatches] = useState([])
  const [activeBatch, setActiveBatch] = useState(null)
  const [blockchainPrep, setBlockchainPrep] = useState(null)
  const [bcProgress, setBcProgress] = useState(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const canIssue = institution?.status === 'APPROVED' && institution?.can_issue_certificates
  const canChain = canIssue && institution?.wallet_verified && institution?.blockchain_authorized

  const loadBatches = useCallback(async () => {
    try {
      const [bRes, sRes] = await Promise.all([
        api.get('/batches', { params: { page: 1, page_size: 20 } }),
        api.get('/students/directory', { params: { page: 1, page_size: 100 } }),
      ])
      setBatches(bRes.data?.items || [])
      setStudents(sRes.data?.items || [])
      setActiveBatch((prev) => {
        if (!prev) return null
        const still = (bRes.data?.items || []).find((x) => x.id === prev.id)
        return still ? { ...prev, ...still } : prev
      })
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load bulk issuance state.')
    }
  }, [])

  useEffect(() => {
    loadBatches()
  }, [loadBatches])

  const openBatchDetail = async (batchId) => {
    setError('')
    try {
      const { data } = await api.get(`/batches/${batchId}`)
      setActiveBatch(data)
      setSubTab('history')
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load batch detail.')
    }
  }

  const downloadFileFromApi = async (path, fallbackName) => {
    setError('')
    try {
      const url = await fetchProtectedBlobUrl(path)
      const a = document.createElement('a')
      a.href = url
      a.download = fallbackName
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1500)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Download failed.')
    }
  }

  const handleUploadSpreadsheet = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setLoading(true)
    setError('')
    try {
      const fd = new FormData()
      fd.append('file', file)
      const { data } = await api.post('/batches/spreadsheet-preview', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setSpreadsheetPreview(data)
      setEditableRows(
        (data.rows || []).map((r) => ({
          ...r,
          graduation_year: r.graduation_year || new Date().getFullYear(),
          issue_date: r.issue_date || config.issue_date,
        })),
      )
      setToast(`Parsed ${data.total_rows} row(s) from ${data.filename}.`)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Spreadsheet validation failed.')
    } finally {
      setLoading(false)
    }
  }

  const handleGenerateSamplePreview = async () => {
    setLoading(true)
    setError('')
    try {
      const sample =
        sourceMode === 'DIRECTORY'
          ? students.find((s) => selectedIds.includes(s.id)) || students[0]
          : editableRows[0]
      const res = await api.post(
        '/batches/sample-preview',
        {
          student_name: sample?.full_name || sample?.student_full_name || 'Sample Graduate',
          registration_number: sample?.registration_number || 'SAMPLE-2026-001',
          degree_or_course: sample?.program || sample?.degree_or_course || 'B.Tech Computer Science',
          department: sample?.department || 'Computer Science',
          graduation_year: Number(sample?.graduation_year || 2026),
          config: {
            ...config,
            degree_or_course_override: config.degree_or_course_override.trim() || null,
            achievement_details: config.achievement_details.trim() || null,
          },
        },
        { responseType: 'blob' },
      )
      if (samplePdfUrl) URL.revokeObjectURL(samplePdfUrl)
      setSamplePdfUrl(URL.createObjectURL(res.data))
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Sample PDF preview failed.')
    } finally {
      setLoading(false)
    }
  }

  const handleConfirmAndGenerate = async () => {
    setLoading(true)
    setError('')
    setToast('')
    try {
      const cleanCfg = {
        ...config,
        degree_or_course_override: config.degree_or_course_override.trim() || null,
        achievement_details: config.achievement_details.trim() || null,
      }
      let created
      if (sourceMode === 'DIRECTORY') {
        const { data } = await api.post('/batches/from-directory', {
          student_ids: selectedIds.length > 0 ? selectedIds : null,
          department: filterDept.trim() || null,
          graduation_year: filterYear ? Number(filterYear) : null,
          config: cleanCfg,
          queue_immediately: true,
        })
        created = data
      } else {
        const validRows = editableRows.filter((r) => r.validation_status !== 'DUPLICATE' && r.validation_status !== 'INVALID')
        if (validRows.length === 0) {
          throw new Error('No valid non-duplicate rows remain for batch issuance.')
        }
        const { data } = await api.post('/batches/from-spreadsheet', {
          source_type: spreadsheetPreview?.file_format === 'CSV' ? 'CSV' : 'EXCEL',
          original_filename: spreadsheetPreview?.filename || 'bulk_upload.xlsx',
          config: cleanCfg,
          rows: validRows.map((r) => ({
            row_index: r.row_index,
            registration_number: r.registration_number,
            student_full_name: r.student_full_name,
            department: r.department,
            degree_or_course: r.degree_or_course,
            specialization: r.specialization || null,
            certificate_type: r.certificate_type || config.certificate_type,
            certificate_title: r.certificate_title || config.certificate_title,
            graduation_year: Number(r.graduation_year),
            issue_date: r.issue_date || config.issue_date,
            academic_achievement: r.academic_achievement || config.achievement_details || null,
            signatory_name: r.signatory_name || config.signatory_name,
            signatory_designation: r.signatory_designation || config.signatory_designation,
          })),
          create_unmatched_students: createUnmatched,
          queue_immediately: true,
        })
        created = data
      }

      // Immediately invoke one persistent worker pass for responsive UX; worker loop also handles any residual queued items
      const { data: processed } = await api.post(`/batches/${created.id}/process-now`)
      setActiveBatch(processed)
      setStep(8)
      setToast(`Batch ${processed.batch_code} finished: ${processed.successful_records}/${processed.total_records} generated.`)
      await loadBatches()
      onUpdated?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Bulk generation batch creation failed.')
    } finally {
      setLoading(false)
    }
  }

  const handlePrepareBatchBlockchain = async (batch) => {
    setError('')
    setToast('')
    setLoading(true)
    try {
      const { data } = await api.post(`/batches/${batch.id}/blockchain/prepare`)
      setBlockchainPrep(data)
      setBcProgress(null)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Could not prepare batch blockchain registration.')
    } finally {
      setLoading(false)
    }
  }

  const handleExecuteBatchBlockchain = async () => {
    if (!blockchainPrep || blockchainPrep.eligible_items.length === 0) return
    setLoading(true)
    setError('')
    setToast('')
    const txs = []
    let failures = 0
    try {
      const total = blockchainPrep.eligible_items.length
      let signErrorMsg = ''
      for (let i = 0; i < total; i += 1) {
        const item = blockchainPrep.eligible_items[i]
        setBcProgress({ current: i + 1, total, certificateCode: item.certificate_code })
        try {
          const res = await submitRegisterCertificateTx({
            contractAddress: blockchainPrep.contract_address,
            abi: blockchainPrep.abi,
            certificateIdBytes32: item.on_chain_certificate_id,
            documentHashBytes32: item.document_hash_bytes32,
            expectedChainId: blockchainPrep.chain_id,
            expectedSender: blockchainPrep.issuer_wallet,
          })
          txs.push({
            certificate_id: item.certificate_id,
            tx_hash: res.txHash,
            sender_wallet: res.senderWallet,
          })
        } catch (signErr) {
          failures += 1
          signErrorMsg = signErr.message || `Transaction cancelled/failed on ${item.certificate_code}`
          break
        }
      }

      if (txs.length > 0) {
        const { data } = await api.post(`/batches/${blockchainPrep.batch_id}/blockchain/submit-txs`, {
          transactions: txs,
        })
        await openBatchDetail(blockchainPrep.batch_id)
        await loadBatches()
        setToast(
          `Blockchain batch submission recorded: ${data.confirmed} confirmed, ${data.pending} confirming, ${data.failed + failures} failed.`,
        )
        if (!signErrorMsg && failures === 0 && data.failed === 0) {
          setBlockchainPrep(null)
        }
        onUpdated?.()
      }
      if (signErrorMsg) {
        setError(signErrorMsg)
      }
    } finally {
      setBcProgress(null)
      setLoading(false)
    }
  }

  const filteredDirectory = students.filter((s) => {
    const dOk = !filterDept.trim() || s.department?.toLowerCase().includes(filterDept.trim().toLowerCase())
    const yOk = !filterYear || String(s.graduation_year) === String(filterYear)
    return dOk && yOk
  })

  return (
    <div className="space-y-6">
      {!canIssue && (
        <div className="flex items-start gap-3 rounded-2xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-950">
          <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-orange-700" />
          <div>
            <p className="font-bold">Bulk Certificate Issuance Disabled</p>
            <p className="mt-0.5">
              Only active APPROVED institutions can initiate bulk generation batches or blockchain registration.
            </p>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs">
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSubTab('wizard')}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${
              subTab === 'wizard' ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700'
            }`}
          >
            8-Step Issuance Wizard
          </button>
          <button
            type="button"
            onClick={() => setSubTab('history')}
            className={`rounded-xl px-4 py-2 text-xs font-semibold ${
              subTab === 'history' ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700'
            }`}
          >
            Batches &amp; Progress ({batches.length})
          </button>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => downloadFileFromApi('/batches/template/xlsx', 'certichain_bulk_issuance_template.xlsx')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            Excel Template (.xlsx)
          </button>
          <button
            type="button"
            onClick={() => downloadFileFromApi('/batches/template/csv', 'certichain_bulk_issuance_template.csv')}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" />
            CSV Template (.csv)
          </button>
        </div>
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

      {subTab === 'wizard' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-6">
          <div className="grid grid-cols-4 gap-2 sm:grid-cols-8">
            {[
              '1. Students',
              '2. Type',
              '3. Template',
              '4. Details',
              '5. Validate',
              '6. Preview',
              '7. Confirm',
              '8. Progress',
            ].map((label, idx) => {
              const sNum = idx + 1
              const active = step === sNum
              const done = step > sNum
              return (
                <button
                  key={label}
                  type="button"
                  onClick={() => sNum <= 7 && setStep(sNum)}
                  className={`rounded-lg px-2 py-2 text-[11px] font-semibold border transition ${
                    active
                      ? 'border-indigo-600 bg-indigo-600 text-white'
                      : done
                        ? 'border-emerald-300 bg-emerald-50 text-emerald-800'
                        : 'border-slate-200 bg-slate-50 text-slate-600'
                  }`}
                >
                  {label}
                </button>
              )
            })}
          </div>

          {step === 1 && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => setSourceMode('DIRECTORY')}
                  className={`inline-flex items-center gap-2 rounded-xl border px-4 py-2 text-xs font-semibold ${
                    sourceMode === 'DIRECTORY' ? 'border-indigo-600 bg-indigo-50 text-indigo-800' : 'border-slate-300'
                  }`}
                >
                  <Users className="h-4 w-4" />
                  Select from Student Directory
                </button>
                <button
                  type="button"
                  onClick={() => setSourceMode('SPREADSHEET')}
                  className={`inline-flex items-center gap-2 rounded-xl border px-4 py-2 text-xs font-semibold ${
                    sourceMode === 'SPREADSHEET' ? 'border-indigo-600 bg-indigo-50 text-indigo-800' : 'border-slate-300'
                  }`}
                >
                  <FileSpreadsheet className="h-4 w-4" />
                  Import Excel / CSV Spreadsheet
                </button>
              </div>

              {sourceMode === 'DIRECTORY' ? (
                <div className="space-y-3">
                  <div className="flex flex-wrap gap-3">
                    <input
                      type="text"
                      value={filterDept}
                      onChange={(e) => setFilterDept(e.target.value)}
                      placeholder="Filter by Department..."
                      className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <input
                      type="number"
                      value={filterYear}
                      onChange={(e) => setFilterYear(e.target.value)}
                      placeholder="Graduation Year..."
                      className="w-40 rounded-xl border border-slate-300 px-3 py-1.5 text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => setSelectedIds(filteredDirectory.map((s) => s.id))}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700"
                    >
                      Select All Visible ({filteredDirectory.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedIds([])}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700"
                    >
                      Clear
                    </button>
                  </div>
                  <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-200 divide-y divide-slate-100">
                    {filteredDirectory.map((s) => {
                      const checked = selectedIds.includes(s.id)
                      return (
                        <label key={s.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-xs cursor-pointer hover:bg-slate-50">
                          <div className="flex items-center gap-3">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={(e) =>
                                setSelectedIds((prev) =>
                                  e.target.checked ? [...prev, s.id] : prev.filter((id) => id !== s.id),
                                )
                              }
                            />
                            <span className="font-mono font-semibold text-indigo-700">{s.registration_number}</span>
                            <span className="font-semibold text-slate-900">{s.full_name}</span>
                          </div>
                          <span className="text-slate-500">
                            {s.department} &bull; {s.program} ({s.graduation_year || '—'})
                          </span>
                        </label>
                      )
                    })}
                  </div>
                </div>
              ) : (
                <div className="rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 p-6 text-center space-y-2">
                  <Upload className="mx-auto h-7 w-7 text-indigo-600" />
                  <p className="text-xs font-semibold text-slate-800">
                    {spreadsheetPreview
                      ? `${spreadsheetPreview.filename}: ${spreadsheetPreview.total_rows} rows parsed`
                      : 'Upload .xlsx or .csv file for bulk certificate generation'}
                  </p>
                  <input type="file" accept=".xlsx,.csv" onChange={handleUploadSpreadsheet} className="text-xs" />
                </div>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="grid gap-3 sm:grid-cols-3">
              {CERT_TYPES.map((ct) => (
                <button
                  key={ct}
                  type="button"
                  onClick={() => setConfig({ ...config, certificate_type: ct })}
                  className={`rounded-xl border p-3.5 text-left text-xs font-semibold ${
                    config.certificate_type === ct
                      ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                      : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  {ct.replaceAll('_', ' ')}
                </button>
              ))}
            </div>
          )}

          {step === 3 && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {TEMPLATES.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setConfig({ ...config, template_id: t.id })}
                    className={`rounded-xl border p-4 text-left text-xs font-semibold ${
                      config.template_id === t.id
                        ? 'border-indigo-600 bg-indigo-50 text-indigo-900'
                        : 'border-slate-200'
                    }`}
                  >
                    {t.name}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap gap-4">
                <label className="text-xs font-semibold text-slate-700">
                  Orientation:
                  <select
                    value={config.orientation}
                    onChange={(e) => setConfig({ ...config, orientation: e.target.value })}
                    className="ml-2 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                  >
                    <option value="landscape">A4 Landscape</option>
                    <option value="portrait">A4 Portrait</option>
                  </select>
                </label>
                <label className="text-xs font-semibold text-slate-700">
                  Accent Color:
                  <input
                    type="color"
                    value={config.accent_color}
                    onChange={(e) => setConfig({ ...config, accent_color: e.target.value })}
                    className="ml-2 h-7 w-12 align-middle"
                  />
                </label>
              </div>
            </div>
          )}

          {step === 4 && (
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Certificate Title *</label>
                <input
                  type="text"
                  value={config.certificate_title}
                  onChange={(e) => setConfig({ ...config, certificate_title: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Issue Date *</label>
                <input
                  type="date"
                  value={config.issue_date}
                  onChange={(e) => setConfig({ ...config, issue_date: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Authorized Signatory Name *</label>
                <input
                  type="text"
                  value={config.signatory_name}
                  onChange={(e) => setConfig({ ...config, signatory_name: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Signatory Designation *</label>
                <input
                  type="text"
                  value={config.signatory_designation}
                  onChange={(e) => setConfig({ ...config, signatory_designation: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>
          )}

          {step === 5 && (
            <div className="space-y-3 text-xs">
              {sourceMode === 'DIRECTORY' ? (
                <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
                  <p className="font-bold text-slate-900">
                    Directory Validation Summary: {selectedIds.length || filteredDirectory.length} student(s) targeted
                  </p>
                  <p className="mt-1 text-slate-600">
                    Duplicate certificates matching active (non-superseded) student, type, program, and graduation year
                    are automatically isolated per row.
                  </p>
                </div>
              ) : spreadsheetPreview ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-xl bg-emerald-50 p-3 font-semibold text-emerald-900">
                      Valid: {spreadsheetPreview.valid_rows}
                    </div>
                    <div className="rounded-xl bg-amber-50 p-3 font-semibold text-amber-900">
                      Unmatched Student: {spreadsheetPreview.unmatched_student_rows}
                    </div>
                    <div className="rounded-xl bg-rose-50 p-3 font-semibold text-rose-900">
                      Invalid / Formula: {spreadsheetPreview.invalid_rows}
                    </div>
                    <div className="rounded-xl bg-slate-100 p-3 font-semibold text-slate-800">
                      Duplicates: {spreadsheetPreview.duplicate_rows}
                    </div>
                  </div>
                  <label className="flex items-center gap-2 font-semibold text-slate-700">
                    <input
                      type="checkbox"
                      checked={createUnmatched}
                      onChange={(e) => setCreateUnmatched(e.target.checked)}
                    />
                    Explicitly create unmatched student directory records during confirmation
                  </label>
                  <div className="max-h-60 overflow-auto rounded-xl border border-slate-200">
                    <table className="min-w-full divide-y divide-slate-200 text-left text-[11px]">
                      <thead className="bg-slate-50 font-semibold text-slate-600">
                        <tr>
                          <th className="px-3 py-2">#</th>
                          <th className="px-3 py-2">Reg No</th>
                          <th className="px-3 py-2">Student Name</th>
                          <th className="px-3 py-2">Program</th>
                          <th className="px-3 py-2">Status</th>
                          <th className="px-3 py-2">Notes</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {editableRows.map((r, i) => (
                          <tr key={r.row_index}>
                            <td className="px-3 py-2">{r.row_index}</td>
                            <td className="px-3 py-2 font-mono">{r.registration_number}</td>
                            <td className="px-3 py-2">
                              <input
                                type="text"
                                value={r.student_full_name}
                                onChange={(e) => {
                                  const next = [...editableRows]
                                  next[i].student_full_name = e.target.value
                                  setEditableRows(next)
                                }}
                                className="rounded border border-slate-200 px-2 py-0.5 text-[11px]"
                              />
                            </td>
                            <td className="px-3 py-2">{r.degree_or_course}</td>
                            <td className="px-3 py-2">
                              <StatusBadge status={r.validation_status} />
                            </td>
                            <td className="px-3 py-2 text-rose-700">{(r.errors || []).join('; ')}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : (
                <p className="text-slate-500">Upload a spreadsheet in Step 1 first.</p>
              )}
            </div>
          )}

          {step === 6 && (
            <div className="space-y-4">
              <button
                type="button"
                disabled={loading}
                onClick={handleGenerateSamplePreview}
                className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800"
              >
                <Eye className="h-4 w-4" />
                {loading ? 'Rendering PDF...' : 'Render Server-Side Sample PDF Preview'}
              </button>
              {samplePdfUrl && (
                <iframe src={samplePdfUrl} title="Bulk Sample Preview" className="h-[460px] w-full rounded-xl border border-slate-200" />
              )}
            </div>
          )}

          {step === 7 && (
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-5 space-y-3 text-xs text-indigo-950">
              <p className="font-bold text-sm">Ready to Queue Persistent Bulk Issuance Batch</p>
              <p>
                Source: <strong>{sourceMode}</strong> &bull; Template: <strong>{config.template_id}</strong> &bull;
                Type: <strong>{config.certificate_type}</strong>
              </p>
              <p>
                Each valid record receives a unique certificate ID, embedded QR verification link, finalized ReportLab PDF,
                and byte-level SHA-256 hash stored privately in PostgreSQL &amp; Docker storage.
              </p>
              <button
                type="button"
                disabled={!canIssue || loading}
                onClick={handleConfirmAndGenerate}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
              >
                <Play className="h-4 w-4" />
                {loading ? 'Generating Batch Certificates...' : 'Confirm & Generate Bulk Certificates'}
              </button>
            </div>
          )}

          {step === 8 && activeBatch && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-xs">
                <div>
                  <span className="font-mono font-bold text-indigo-800">{activeBatch.batch_code}</span>{' '}
                  <StatusBadge status={activeBatch.status} />
                  <p className="mt-1 text-slate-700">
                    Succeeded: <strong>{activeBatch.successful_records}</strong> / {activeBatch.total_records} &bull;
                    Failed: <strong>{activeBatch.failed_records}</strong> &bull; Skipped:{' '}
                    <strong>{activeBatch.skipped_records}</strong>
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSubTab('history')}
                  className="rounded-lg bg-indigo-600 px-3.5 py-2 font-semibold text-white"
                >
                  Inspect Batch &amp; Register On-Chain &rarr;
                </button>
              </div>
            </div>
          )}

          {step < 8 && (
            <div className="flex justify-between border-t border-slate-100 pt-4">
              <button
                type="button"
                disabled={step <= 1}
                onClick={() => setStep((s) => Math.max(1, s - 1))}
                className="rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700 disabled:opacity-40"
              >
                Previous Step
              </button>
              {step < 7 && (
                <button
                  type="button"
                  onClick={() => setStep((s) => Math.min(7, s + 1))}
                  className="rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  Continue &rarr;
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {subTab === 'history' && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white shadow-xs overflow-hidden">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <h3 className="text-sm font-bold text-slate-900">{t('panels.bulkBatchesTitle')}</h3>
              <button
                type="button"
                onClick={loadBatches}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700"
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Refresh
              </button>
            </div>
            {batches.length === 0 ? (
              <div className="p-6">
                <EmptyState
                  icon={FileSpreadsheet}
                  title="No Issuance Batches Yet"
                  description="Use the 8-Step Issuance Wizard to create your first persistent batch."
                />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                  <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                    <tr>
                      <th className="px-4 py-3">Batch Code</th>
                      <th className="px-4 py-3">Source</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3">Generated</th>
                      <th className="px-4 py-3">On-Chain Confirmed</th>
                      <th className="px-4 py-3">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {batches.map((b) => (
                      <tr key={b.id} className="hover:bg-slate-50">
                        <td className="px-4 py-3 font-mono font-bold text-indigo-700">{b.batch_code}</td>
                        <td className="px-4 py-3">{b.source_type}</td>
                        <td className="px-4 py-3">
                          <StatusBadge status={b.status} />
                        </td>
                        <td className="px-4 py-3">
                          {b.successful_records}/{b.total_records}{' '}
                          {b.failed_records > 0 && <span className="text-rose-600">({b.failed_records} failed)</span>}
                        </td>
                        <td className="px-4 py-3">
                          <span className="font-semibold text-emerald-700">{b.blockchain_confirmed}</span> confirmed
                        </td>
                        <td className="px-4 py-3">
                          <button
                            type="button"
                            onClick={() => openBatchDetail(b.id)}
                            className="font-semibold text-indigo-600 hover:underline"
                          >
                            Manage &rarr;
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {activeBatch && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-sm font-bold text-indigo-700">{activeBatch.batch_code}</span>
                    <StatusBadge status={activeBatch.status} />
                  </div>
                  <p className="mt-1 text-xs text-slate-600">
                    Template: {activeBatch.template_id} &bull; Total: {activeBatch.total_records} &bull; Succeeded:{' '}
                    {activeBatch.successful_records} &bull; Failed: {activeBatch.failed_records}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  {activeBatch.successful_records > 0 && (
                    <button
                      type="button"
                      onClick={() => downloadFileFromApi(`/batches/${activeBatch.id}/zip`, `${activeBatch.batch_code}.zip`)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                    >
                      <Archive className="h-3.5 w-3.5" />
                      Download Secure ZIP
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() =>
                      downloadFileFromApi(`/batches/${activeBatch.id}/reports/summary`, `${activeBatch.batch_code}_summary.csv`)
                    }
                    className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700"
                  >
                    Summary CSV
                  </button>
                  {activeBatch.failed_records > 0 && (
                    <button
                      type="button"
                      onClick={async () => {
                        setLoading(true)
                        try {
                          const { data } = await api.post(`/batches/${activeBatch.id}/retry-failed`)
                          setActiveBatch(data)
                          await loadBatches()
                        } catch (err) {
                          setError(err.message)
                        } finally {
                          setLoading(false)
                        }
                      }}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-amber-600 px-3 py-1.5 text-xs font-semibold text-white"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                      Retry Failed Items
                    </button>
                  )}
                  {['READY', 'QUEUED', 'PROCESSING'].includes(activeBatch.status) && (
                    <button
                      type="button"
                      onClick={async () => {
                        const { data } = await api.post(`/batches/${activeBatch.id}/cancel`)
                        setActiveBatch(data)
                        await loadBatches()
                      }}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800"
                    >
                      <Ban className="h-3.5 w-3.5" />
                      Cancel Batch
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={!canChain || loading}
                    onClick={() => handlePrepareBatchBlockchain(activeBatch)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    <Blocks className="h-3.5 w-3.5" />
                    Register Batch On-Chain
                  </button>
                </div>
              </div>

              {blockchainPrep && blockchainPrep.batch_id === activeBatch.id && (
                <div className="rounded-xl border border-indigo-200 bg-indigo-50/70 p-4 space-y-3 text-xs text-indigo-950">
                  <p className="font-bold">
                    Bulk Blockchain Registration Ready &mdash; {blockchainPrep.confirmations_required_count} MetaMask
                    Wallet Signature(s) Required
                  </p>
                  <p>
                    Issuer Wallet: <span className="font-mono">{blockchainPrep.issuer_wallet}</span> &bull; Eligible:{' '}
                    <strong>{blockchainPrep.eligible_items.length}</strong> &bull; Ineligible/Skipped:{' '}
                    <strong>{blockchainPrep.ineligible_items.length}</strong>
                  </p>
                  {bcProgress && (
                    <p className="font-semibold text-indigo-800">
                      Signing {bcProgress.current} of {bcProgress.total}: {bcProgress.certificateCode}...
                    </p>
                  )}
                  <button
                    type="button"
                    disabled={loading || blockchainPrep.eligible_items.length === 0}
                    onClick={handleExecuteBatchBlockchain}
                    className="rounded-xl bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Sign &amp; Submit {blockchainPrep.eligible_items.length} Certificate Transaction(s)
                  </button>
                </div>
              )}

              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6 text-xs">
                <div className="rounded-xl bg-slate-50 p-3">
                  Awaiting Sig: <strong>{activeBatch.blockchain_awaiting_signature}</strong>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  Submitted: <strong>{activeBatch.blockchain_submitted}</strong>
                </div>
                <div className="rounded-xl bg-slate-50 p-3">
                  Confirming: <strong>{activeBatch.blockchain_confirming}</strong>
                </div>
                <div className="rounded-xl bg-emerald-50 p-3 text-emerald-900">
                  Confirmed: <strong>{activeBatch.blockchain_confirmed}</strong>
                </div>
                <div className="rounded-xl bg-rose-50 p-3 text-rose-900">
                  Failed: <strong>{activeBatch.blockchain_failed}</strong>
                </div>
                <div className="rounded-xl bg-amber-50 p-3 text-amber-900">
                  Reconcile: <strong>{activeBatch.blockchain_reconciliation_required}</strong>
                </div>
              </div>

              <div className="overflow-x-auto rounded-xl border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
                  <thead className="bg-slate-50 font-semibold text-slate-600">
                    <tr>
                      <th className="px-3 py-2">#</th>
                      <th className="px-3 py-2">Student</th>
                      <th className="px-3 py-2">Certificate Code</th>
                      <th className="px-3 py-2">Item Status</th>
                      <th className="px-3 py-2">Error / Tx</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {(activeBatch.items || []).map((it) => (
                      <tr key={it.id}>
                        <td className="px-3 py-2">{it.row_index}</td>
                        <td className="px-3 py-2">
                          {it.student_full_name} (<span className="font-mono">{it.registration_number}</span>)
                        </td>
                        <td className="px-3 py-2 font-mono font-semibold text-indigo-700">
                          {it.certificate_code || '—'}
                        </td>
                        <td className="px-3 py-2">
                          <StatusBadge status={it.certificate_status || it.status} />
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px] text-slate-600">
                          {it.error_message || it.tx_hash || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
