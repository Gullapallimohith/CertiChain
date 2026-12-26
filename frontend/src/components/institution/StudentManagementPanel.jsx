import { useCallback, useEffect, useState } from 'react'
import {
  Users,
  UserPlus,
  FileSpreadsheet,
  Search,
  Download,
  Upload,
  Archive,
  Link2,
  Edit3,
  CheckCircle2,
  AlertCircle,
  X,
} from 'lucide-react'
import StatCard from '../common/StatCard'
import { useTranslation } from 'react-i18next'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'
import api, { fetchProtectedBlobUrl } from '../../services/api'

const INITIAL_STUDENT_FORM = {
  full_name: '',
  registration_number: '',
  roll_number: '',
  email: '',
  department: '',
  program: '',
  specialization: '',
  academic_year: '',
  enrollment_year: '',
  graduation_year: '',
  academic_status: 'ACTIVE',
  cgpa_or_percentage: '',
  honors_or_distinctions: '',
}

export default function StudentManagementPanel({ onError, onToast }) {
  const { t } = useTranslation('dashboards')
  const [subTab, setSubTab] = useState('directory')
  const [directory, setDirectory] = useState({
    items: [],
    total: 0,
    page: 1,
    page_size: 8,
    stats: {},
    departments: [],
    programs: [],
  })
  const [search, setSearch] = useState('')
  const [deptFilter, setDeptFilter] = useState('')
  const [programFilter, setProgramFilter] = useState('')
  const [gradYearFilter, setGradYearFilter] = useState('')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)

  const [form, setForm] = useState(INITIAL_STUDENT_FORM)
  const [editingStudent, setEditingStudent] = useState(null)
  const [saving, setSaving] = useState(false)
  const [linkInviteInfo, setLinkInviteInfo] = useState(null)

  // Import state
  const [importPreview, setImportPreview] = useState(null)
  const [importRows, setImportRows] = useState([])
  const [importSummary, setImportSummary] = useState(null)
  const [importing, setImporting] = useState(false)

  const loadDirectory = useCallback(async () => {
    setLoading(true)
    try {
      const params = { page, page_size: 8 }
      if (search.trim()) params.search = search.trim()
      if (deptFilter) params.department = deptFilter
      if (programFilter) params.program = programFilter
      if (gradYearFilter) params.graduation_year = Number(gradYearFilter)
      const { data } = await api.get('/students/directory', { params })
      setDirectory(data)
    } catch (err) {
      onError(err.message || 'Failed to load student directory.')
    } finally {
      setLoading(false)
    }
  }, [page, search, deptFilter, programFilter, gradYearFilter, onError])

  useEffect(() => {
    loadDirectory()
  }, [loadDirectory])

  const handleCreateOrUpdate = async (e) => {
    e.preventDefault()
    onError('')
    setSaving(true)
    try {
      const payload = {
        ...form,
        enrollment_year: form.enrollment_year ? Number(form.enrollment_year) : null,
        graduation_year: form.graduation_year ? Number(form.graduation_year) : null,
        roll_number: form.roll_number || null,
        specialization: form.specialization || null,
        academic_year: form.academic_year || null,
        cgpa_or_percentage: form.cgpa_or_percentage || null,
        honors_or_distinctions: form.honors_or_distinctions || null,
      }
      if (editingStudent) {
        await api.put(`/students/${editingStudent.id}`, payload)
        onToast(`Updated student ${form.full_name}.`)
      } else {
        await api.post('/students', payload)
        onToast(`Added student ${form.full_name} (${form.registration_number}).`)
      }
      setForm(INITIAL_STUDENT_FORM)
      setEditingStudent(null)
      setSubTab('directory')
      await loadDirectory()
    } catch (err) {
      onError(err.message || 'Could not save student record.')
    } finally {
      setSaving(false)
    }
  }

  const handleArchive = async (stu) => {
    try {
      await api.post(`/students/${stu.id}/archive`)
      onToast(`Archived student ${stu.registration_number}.`)
      await loadDirectory()
    } catch (err) {
      onError(err.message || 'Could not archive student.')
    }
  }

  const handleSendLinkInvite = async (stu) => {
    try {
      const { data } = await api.post(`/students/${stu.id}/send-link-invite`)
      setLinkInviteInfo({ student: stu, ...data })
      onToast(`Verification link token created for ${stu.full_name}.`)
      await loadDirectory()
    } catch (err) {
      onError(err.message || 'Could not generate linking token.')
    }
  }

  const handleDownloadTemplate = async () => {
    try {
      const blobUrl = await fetchProtectedBlobUrl('/students/import/template')
      const a = document.createElement('a')
      a.href = blobUrl
      a.download = 'certichain_student_import_template.xlsx'
      a.click()
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
    } catch (err) {
      onError(err.message || 'Could not download sample template.')
    }
  }

  const handleSpreadsheetUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    onError('')
    setImportSummary(null)
    setImporting(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const { data } = await api.post('/students/import/preview', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setImportPreview(data)
      setImportRows(data.rows || [])
    } catch (err) {
      onError(err.message || 'Failed to parse spreadsheet.')
    } finally {
      setImporting(false)
      e.target.value = ''
    }
  }

  const handleEditImportCell = (idx, field, value) => {
    setImportRows((prev) =>
      prev.map((r, i) => (i === idx ? { ...r, data: { ...r.data, [field]: value } } : r)),
    )
  }

  const handleConfirmImport = async () => {
    if (!importPreview) return
    setImporting(true)
    onError('')
    try {
      const payload = {
        filename: importPreview.filename,
        file_format: importPreview.file_format,
        rows: importRows.map((r) => ({ row_number: r.row_number, ...r.data })),
      }
      const { data } = await api.post('/students/import/confirm', payload)
      setImportSummary(data)
      onToast(`Imported ${data.imported_rows} student(s); skipped ${data.skipped_rows}.`)
      await loadDirectory()
    } catch (err) {
      onError(err.message || 'Bulk student import failed.')
    } finally {
      setImporting(false)
    }
  }

  const handleDownloadErrorReport = async () => {
    const rowsToExport =
      importSummary?.error_rows || importRows.filter((r) => !r.is_valid)
    try {
      const res = await api.post('/students/import/error-report', rowsToExport, { responseType: 'blob' })
      const url = URL.createObjectURL(res.data)
      const a = document.createElement('a')
      a.href = url
      a.download = 'student_import_errors.csv'
      a.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (err) {
      onError(err.message || 'Failed to export error report.')
    }
  }

  const stats = directory.stats || {}
  const totalPages = Math.max(1, Math.ceil((directory.total || 0) / (directory.page_size || 8)))

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard title="Total Students" value={stats.total_students ?? 0} icon={Users} accent="indigo" />
        <StatCard title="Active Students" value={stats.active_students ?? 0} icon={CheckCircle2} accent="emerald" />
        <StatCard title="Graduated" value={stats.graduated_students ?? 0} icon={Users} accent="sky" />
        <StatCard title="Archived" value={stats.archived_students ?? 0} icon={Archive} accent="slate" />
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { id: 'directory', label: 'Student Directory', icon: Users },
          { id: 'add', label: editingStudent ? 'Edit Student' : 'Add Student', icon: UserPlus },
          { id: 'import', label: 'Import Excel / CSV', icon: FileSpreadsheet },
        ].map((tab) => {
          const Icon = tab.icon
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => {
                if (tab.id !== 'add') setEditingStudent(null)
                setSubTab(tab.id)
              }}
              className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold transition ${
                subTab === tab.id
                  ? 'bg-indigo-600 text-white'
                  : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50'
              }`}
            >
              <Icon className="h-4 w-4" />
              {tab.label}
            </button>
          )
        })}
      </div>

      {linkInviteInfo && (
        <div className="flex items-start justify-between gap-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
          <div className="space-y-1">
            <p className="font-bold">
              Student Verification Token for {linkInviteInfo.student.full_name} (
              {linkInviteInfo.student.registration_number})
            </p>
            <p className="break-all font-mono text-[11px]">{linkInviteInfo.verification_token}</p>
            <p className="text-[11px]">
              SMTP is not configured. Share this token + registration number with the student to link their account in
              Student Portal &rarr; Link Academic Record.
            </p>
          </div>
          <button type="button" onClick={() => setLinkInviteInfo(null)} className="p-1">
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {subTab === 'directory' && (
        <div className="space-y-4">
          <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 sm:grid-cols-4">
            <div className="relative sm:col-span-2">
              <Search className="absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  setPage(1)
                }}
                placeholder="Search name, reg no, roll no, or email..."
                className="w-full rounded-xl border border-slate-200 py-2 pr-3 pl-9 text-xs"
              />
            </div>
            <select
              value={deptFilter}
              onChange={(e) => {
                setDeptFilter(e.target.value)
                setPage(1)
              }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
            >
              <option value="">All Departments</option>
              {(directory.departments || []).map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
            <div className="flex gap-2">
              <select
                value={programFilter}
                onChange={(e) => {
                  setProgramFilter(e.target.value)
                  setPage(1)
                }}
                className="flex-1 rounded-xl border border-slate-200 px-3 py-2 text-xs"
              >
                <option value="">All Programs</option>
                {(directory.programs || []).map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
              <input
                type="number"
                value={gradYearFilter}
                onChange={(e) => {
                  setGradYearFilter(e.target.value)
                  setPage(1)
                }}
                placeholder="Year"
                className="w-20 rounded-xl border border-slate-200 px-2.5 py-2 text-xs"
              />
            </div>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Reg. No.</th>
                  <th className="px-4 py-3">Student</th>
                  <th className="px-4 py-3">Program &amp; Dept</th>
                  <th className="px-4 py-3">Status &amp; Link</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-slate-400">
                      Loading students...
                    </td>
                  </tr>
                ) : directory.items.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="p-6">
                      <EmptyState
                        icon={Users}
                        title="No Students Found"
                        description="Add students manually or import a spreadsheet via Excel / CSV."
                      />
                    </td>
                  </tr>
                ) : (
                  directory.items.map((stu) => (
                    <tr key={stu.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3 font-mono font-semibold text-slate-800">{stu.registration_number}</td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{stu.full_name}</p>
                        <p className="text-slate-500">{stu.email}</p>
                      </td>
                      <td className="px-4 py-3 text-slate-700">
                        <p>{stu.program}</p>
                        <p className="text-slate-500">
                          {stu.department} {stu.graduation_year ? `• ${stu.graduation_year}` : ''}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          <StatusBadge status={stu.academic_status} />
                          <StatusBadge status={stu.link_status === 'VERIFIED' ? 'LINKED' : stu.link_status} />
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setEditingStudent(stu)
                              setForm({
                                full_name: stu.full_name,
                                registration_number: stu.registration_number,
                                roll_number: stu.roll_number || '',
                                email: stu.email,
                                department: stu.department,
                                program: stu.program,
                                specialization: stu.specialization || '',
                                academic_year: stu.academic_year || '',
                                enrollment_year: stu.enrollment_year || '',
                                graduation_year: stu.graduation_year || '',
                                academic_status: stu.academic_status,
                                cgpa_or_percentage: stu.cgpa_or_percentage || '',
                                honors_or_distinctions: stu.honors_or_distinctions || '',
                              })
                              setSubTab('add')
                            }}
                            className="rounded-lg border border-slate-200 px-2 py-1 font-medium text-slate-700 hover:bg-slate-100"
                            title="Edit"
                          >
                            <Edit3 className="h-3.5 w-3.5" />
                          </button>
                          {stu.link_status !== 'VERIFIED' && (
                            <button
                              type="button"
                              onClick={() => handleSendLinkInvite(stu)}
                              className="rounded-lg bg-indigo-50 px-2 py-1 font-semibold text-indigo-700 hover:bg-indigo-100"
                              title="Send account linking invite"
                            >
                              <Link2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => handleArchive(stu)}
                            className="rounded-lg bg-slate-100 px-2 py-1 text-slate-600 hover:bg-rose-50 hover:text-rose-700"
                            title="Archive student"
                          >
                            <Archive className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>

          <div className="flex items-center justify-between text-xs text-slate-600">
            <span>
              Page {page} of {totalPages} ({directory.total} students)
            </span>
            <div className="flex gap-2">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => p - 1)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1 disabled:opacity-50"
              >
                Previous
              </button>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
                className="rounded-lg border border-slate-200 bg-white px-3 py-1 disabled:opacity-50"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}

      {subTab === 'add' && (
        <form
          onSubmit={handleCreateOrUpdate}
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4"
        >
          <h3 className="text-base font-bold text-slate-900">
            {editingStudent ? `Edit Student (${editingStudent.registration_number})` : 'Add New Student'}
          </h3>
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700">Full Name *</label>
              <input
                type="text"
                required
                value={form.full_name}
                onChange={(e) => setForm((f) => ({ ...f, full_name: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Registration Number *</label>
              <input
                type="text"
                required
                disabled={Boolean(editingStudent)}
                value={form.registration_number}
                onChange={(e) => setForm((f) => ({ ...f, registration_number: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm disabled:bg-slate-100"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Roll Number</label>
              <input
                type="text"
                value={form.roll_number}
                onChange={(e) => setForm((f) => ({ ...f, roll_number: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Email Address *</label>
              <input
                type="email"
                required
                value={form.email}
                onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Department *</label>
              <input
                type="text"
                required
                value={form.department}
                onChange={(e) => setForm((f) => ({ ...f, department: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Degree / Program *</label>
              <input
                type="text"
                required
                value={form.program}
                onChange={(e) => setForm((f) => ({ ...f, program: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Specialization</label>
              <input
                type="text"
                value={form.specialization}
                onChange={(e) => setForm((f) => ({ ...f, specialization: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Academic Year</label>
              <input
                type="text"
                value={form.academic_year}
                onChange={(e) => setForm((f) => ({ ...f, academic_year: e.target.value }))}
                placeholder="2022-2026"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Academic Status</label>
              <select
                value={form.academic_status}
                onChange={(e) => setForm((f) => ({ ...f, academic_status: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="ACTIVE">Active</option>
                <option value="GRADUATED">Graduated</option>
                <option value="ALUMNI">Alumni</option>
                <option value="WITHDRAWN">Withdrawn</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Admission Year</label>
              <input
                type="number"
                value={form.enrollment_year}
                onChange={(e) => setForm((f) => ({ ...f, enrollment_year: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Graduation Year</label>
              <input
                type="number"
                value={form.graduation_year}
                onChange={(e) => setForm((f) => ({ ...f, graduation_year: e.target.value }))}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">CGPA / Percentage</label>
              <input
                type="text"
                value={form.cgpa_or_percentage}
                onChange={(e) => setForm((f) => ({ ...f, cgpa_or_percentage: e.target.value }))}
                placeholder="8.95 CGPA"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="sm:col-span-3">
              <label className="block text-xs font-semibold text-slate-700">Honors / Distinctions</label>
              <input
                type="text"
                value={form.honors_or_distinctions}
                onChange={(e) => setForm((f) => ({ ...f, honors_or_distinctions: e.target.value }))}
                placeholder="First Class with Distinction"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="flex gap-3">
            <button
              type="submit"
              disabled={saving}
              className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {saving ? 'Saving...' : editingStudent ? 'Update Student' : 'Create Student'}
            </button>
            {editingStudent && (
              <button
                type="button"
                onClick={() => {
                  setEditingStudent(null)
                  setForm(INITIAL_STUDENT_FORM)
                }}
                className="rounded-xl border border-slate-200 px-4 py-2.5 text-xs font-semibold text-slate-700"
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      )}

      {subTab === 'import' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-base font-bold text-slate-900">{t('panels.studentImportTitle')}</h3>
              <p className="text-xs text-slate-500">
                Download the template, upload your roster, edit any invalid rows inline, and confirm transactional import.
              </p>
            </div>
            <button
              type="button"
              onClick={handleDownloadTemplate}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-4 w-4 text-indigo-600" />
              Download Sample .xlsx Template
            </button>
          </div>

          <label className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-6 py-8 text-center hover:border-indigo-400">
            <Upload className="h-7 w-7 text-indigo-600" />
            <span className="mt-2 text-sm font-semibold text-slate-800">
              {importing ? 'Processing spreadsheet...' : 'Select .xlsx or .csv Student Roster'}
            </span>
            <input type="file" accept=".xlsx,.csv" className="hidden" onChange={handleSpreadsheetUpload} />
          </label>

          {importPreview && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 p-3 text-xs">
                <span>
                  File: <strong>{importPreview.filename}</strong> &bull; Total: {importPreview.total_rows} &bull; Valid:{' '}
                  <strong className="text-emerald-700">{importPreview.valid_count}</strong> &bull; Invalid/Duplicate:{' '}
                  <strong className="text-rose-700">{importPreview.invalid_count}</strong>
                </span>
                <div className="flex gap-2">
                  {(importPreview.invalid_count > 0 || (importSummary?.skipped_rows ?? 0) > 0) && (
                    <button
                      type="button"
                      onClick={handleDownloadErrorReport}
                      className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 font-semibold text-rose-700"
                    >
                      Download Error CSV
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={importing || importRows.length === 0}
                    onClick={handleConfirmImport}
                    className="rounded-lg bg-indigo-600 px-4 py-1.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                  >
                    Confirm Import
                  </button>
                </div>
              </div>

              <div className="max-h-72 overflow-auto rounded-xl border border-slate-200">
                <table className="min-w-full divide-y divide-slate-200 text-xs">
                  <thead className="bg-slate-50 font-semibold text-slate-600">
                    <tr>
                      <th className="px-3 py-2">Row</th>
                      <th className="px-3 py-2">Reg No</th>
                      <th className="px-3 py-2">Full Name</th>
                      <th className="px-3 py-2">Email</th>
                      <th className="px-3 py-2">Validation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {importRows.map((row, idx) => (
                      <tr key={row.row_number} className={row.is_valid ? 'bg-white' : 'bg-rose-50/40'}>
                        <td className="px-3 py-2 font-mono">{row.row_number}</td>
                        <td className="px-3 py-2">
                          <input
                            type="text"
                            value={row.data.registration_number || ''}
                            onChange={(e) => handleEditImportCell(idx, 'registration_number', e.target.value)}
                            className="w-28 rounded border border-slate-200 px-2 py-1 font-mono"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="text"
                            value={row.data.full_name || ''}
                            onChange={(e) => handleEditImportCell(idx, 'full_name', e.target.value)}
                            className="w-36 rounded border border-slate-200 px-2 py-1"
                          />
                        </td>
                        <td className="px-3 py-2">
                          <input
                            type="text"
                            value={row.data.email || ''}
                            onChange={(e) => handleEditImportCell(idx, 'email', e.target.value)}
                            className="w-44 rounded border border-slate-200 px-2 py-1"
                          />
                        </td>
                        <td className="px-3 py-2">
                          {row.errors.length === 0 ? (
                            <span className="text-emerald-700 font-semibold">Valid</span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-rose-700">
                              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                              {row.errors.join(' ')}
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {importSummary && (
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900">
              <strong>Import Completed:</strong> Imported {importSummary.imported_rows} of {importSummary.total_rows}{' '}
              rows ({importSummary.skipped_rows} skipped).
            </div>
          )}
        </div>
      )}
    </div>
  )
}
