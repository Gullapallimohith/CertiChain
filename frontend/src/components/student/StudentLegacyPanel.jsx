import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  FileUp,
  Upload,
  Eye,
  Download,
  QrCode,
  CheckCircle2,
  Clock,
  AlertTriangle,
  XCircle,
  Blocks,
  FileText,
  FileCheck2,
  Plus,
  X,
  ExternalLink,
} from 'lucide-react'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useTranslation } from 'react-i18next'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'
import { useAuth } from '../../context/AuthContext'

const CERT_TYPES = [
  { value: 'DEGREE', label: 'Degree Certificate' },
  { value: 'PROVISIONAL', label: 'Provisional Certificate' },
  { value: 'COURSE_COMPLETION', label: 'Course Completion Certificate' },
  { value: 'DIPLOMA', label: 'Diploma Certificate' },
  { value: 'INTERNSHIP', label: 'Internship Certificate' },
  { value: 'PARTICIPATION', label: 'Participation Certificate' },
  { value: 'ACHIEVEMENT', label: 'Achievement Certificate' },
  { value: 'TRANSCRIPT', label: 'Academic Transcript' },
  { value: 'CUSTOM', label: 'Custom Credential' },
]

export default function StudentLegacyPanel({ onDataChanged }) {
  const { t } = useTranslation('dashboards')
  const { user } = useAuth()
  const [requests, setRequests] = useState([])
  const [institutions, setInstitutions] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const [showForm, setShowForm] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [dragOver, setDragOver] = useState(false)
  const [pdfFile, setPdfFile] = useState(null)
  const [supportFiles, setSupportFiles] = useState([])
  const [form, setForm] = useState({
    target_institution_id: '',
    claimed_student_name: user?.fullName || '',
    claimed_registration_number: '',
    claimed_institution_name: '',
    certificate_type: 'DEGREE',
    claimed_degree_or_course: '',
    claimed_department: '',
    claimed_graduation_year: String(new Date().getFullYear() - 2),
    original_certificate_number: '',
    claimed_issue_date: '',
  })

  const [selectedReq, setSelectedReq] = useState(null)
  const [addInfoNote, setAddInfoNote] = useState('')
  const [addInfoFiles, setAddInfoFiles] = useState([])
  const [submittingAddInfo, setSubmittingAddInfo] = useState(false)

  const [previewModal, setPreviewModal] = useState(null)
  const [qrModal, setQrModal] = useState(null)

  const loadLegacyData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [reqRes, instRes] = await Promise.all([
        api.get('/legacy/requests/my'),
        api.get('/institutions/approved/public'),
      ])
      const list = reqRes.data || []
      setRequests(list)
      setInstitutions(instRes.data || [])
      setSelectedReq((prev) => (prev ? list.find((r) => r.id === prev.id) || list[0] || null : list[0] || null))
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load legacy verification requests.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadLegacyData()
  }, [loadLegacyData])

  const handleSelectInstitution = (instId) => {
    const inst = institutions.find((i) => i.id === instId)
    setForm((prev) => ({
      ...prev,
      target_institution_id: instId,
      claimed_institution_name: inst ? inst.name : prev.claimed_institution_name,
    }))
  }

  const handleFilePick = (file) => {
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setError('Original legacy certificate must be a valid .pdf document.')
      return
    }
    setError('')
    setPdfFile(file)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!pdfFile) {
      setError('Upload your original unmodified legacy certificate PDF.')
      return
    }
    setError('')
    setToast('')
    setSubmitting(true)
    try {
      const fd = new FormData()
      fd.append('target_institution_id', form.target_institution_id)
      fd.append('claimed_student_name', form.claimed_student_name.trim())
      fd.append('claimed_registration_number', form.claimed_registration_number.trim())
      fd.append('claimed_institution_name', form.claimed_institution_name.trim())
      fd.append('certificate_type', form.certificate_type)
      fd.append('claimed_degree_or_course', form.claimed_degree_or_course.trim())
      fd.append('claimed_department', form.claimed_department.trim())
      fd.append('claimed_graduation_year', form.claimed_graduation_year)
      fd.append('original_certificate_number', form.original_certificate_number.trim())
      if (form.claimed_issue_date) {
        fd.append('claimed_issue_date', form.claimed_issue_date)
      }
      fd.append('certificate_pdf', pdfFile)
      supportFiles.forEach((f) => fd.append('supporting_files', f))

      const { data } = await api.post('/legacy/requests', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setToast(`Legacy verification request ${data.request_code} submitted cleanly with original SHA-256 preserved.`)
      setShowForm(false)
      setPdfFile(null)
      setSupportFiles([])
      await loadLegacyData()
      setSelectedReq(data)
      onDataChanged?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Legacy submission failed.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleAdditionalInfoSubmit = async (e) => {
    e.preventDefault()
    if (!selectedReq) return
    setError('')
    setToast('')
    setSubmittingAddInfo(true)
    try {
      const fd = new FormData()
      if (addInfoNote.trim()) fd.append('note', addInfoNote.trim())
      addInfoFiles.forEach((f) => fd.append('supporting_files', f))
      const { data } = await api.post(`/legacy/requests/${selectedReq.id}/additional-info`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setToast(`Additional information uploaded for ${data.request_code}. Status returned to Under Review.`)
      setAddInfoNote('')
      setAddInfoFiles([])
      await loadLegacyData()
      setSelectedReq(data)
      onDataChanged?.()
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to upload additional details.')
    } finally {
      setSubmittingAddInfo(false)
    }
  }

  const handleOpenBlob = async (path, title, filename, download = false, isImage = false) => {
    setError('')
    try {
      const url = await fetchProtectedBlobUrl(path)
      if (download) {
        const a = document.createElement('a')
        a.href = url
        a.download = filename
        a.click()
        setTimeout(() => URL.revokeObjectURL(url), 1500)
        return
      }
      setPreviewModal({ url, title, isImage })
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Unable to load protected document.')
    }
  }

  const handleOpenQr = async (reqItem) => {
    try {
      const url = await fetchProtectedBlobUrl(`/legacy/requests/${reqItem.id}/qr`)
      setQrModal({ req: reqItem, url })
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'QR code is not yet generated for this request.')
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div>
          <h2 className="text-base font-bold text-slate-900">{t('panels.studentLegacyTitle')}</h2>
          <p className="text-xs text-slate-500">
            Submit credentials issued prior to your institution joining CertiChain. Your original PDF is preserved
            byte-for-byte without modification; a separate Digital Verification Report is issued after approval.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowForm((s) => !s)}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
        >
          <Plus className="h-4 w-4" />
          {showForm ? 'Close Submission Form' : 'Submit Legacy Certificate'}
        </button>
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

      {showForm && (
        <form onSubmit={handleSubmit} className="rounded-2xl border border-indigo-200 bg-white p-6 shadow-xs space-y-5">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-bold text-slate-900">{t('panels.studentLegacyFormTitle')}</h3>
              <p className="text-xs text-slate-500">
                Legacy certificates require manual verification against official registrar records; OCR alone never
                authenticates credentials.
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700">Target Issuing Institution *</label>
              <select
                required
                value={form.target_institution_id}
                onChange={(e) => handleSelectInstitution(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                <option value="">Select Approved Institution</option>
                {institutions.map((inst) => (
                  <option key={inst.id} value={inst.id}>
                    {inst.name} ({inst.institution_code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Full Student Name on Certificate *</label>
              <input
                type="text"
                required
                value={form.claimed_student_name}
                onChange={(e) => setForm({ ...form, claimed_student_name: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Registration / Roll Number *</label>
              <input
                type="text"
                required
                value={form.claimed_registration_number}
                onChange={(e) => setForm({ ...form, claimed_registration_number: e.target.value })}
                placeholder="e.g., 2018CSE042"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Certificate Type *</label>
              <select
                required
                value={form.certificate_type}
                onChange={(e) => setForm({ ...form, certificate_type: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
              >
                {CERT_TYPES.map((ct) => (
                  <option key={ct.value} value={ct.value}>
                    {ct.label}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Degree / Course Name *</label>
              <input
                type="text"
                required
                value={form.claimed_degree_or_course}
                onChange={(e) => setForm({ ...form, claimed_degree_or_course: e.target.value })}
                placeholder="e.g., B.Tech Computer Science"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Department *</label>
              <input
                type="text"
                required
                value={form.claimed_department}
                onChange={(e) => setForm({ ...form, claimed_department: e.target.value })}
                placeholder="e.g., Computer Science"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Graduation Year *</label>
              <input
                type="number"
                required
                min={1950}
                max={2100}
                value={form.claimed_graduation_year}
                onChange={(e) => setForm({ ...form, claimed_graduation_year: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Original Certificate Number *</label>
              <input
                type="text"
                required
                value={form.original_certificate_number}
                onChange={(e) => setForm({ ...form, original_certificate_number: e.target.value })}
                placeholder="e.g., UNI-DEG-2018-0421"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700">Original Issue Date (Optional)</label>
              <input
                type="date"
                value={form.claimed_issue_date}
                onChange={(e) => setForm({ ...form, claimed_issue_date: e.target.value })}
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
              />
            </div>
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragOver(false)
              handleFilePick(e.dataTransfer.files?.[0])
            }}
            className={`rounded-2xl border-2 border-dashed p-6 text-center transition ${
              dragOver ? 'border-indigo-500 bg-indigo-50' : 'border-slate-300 bg-slate-50/70'
            }`}
          >
            <Upload className="mx-auto h-7 w-7 text-indigo-600" />
            <p className="mt-2 text-xs font-semibold text-slate-800">
              {pdfFile
                ? `Selected Original PDF: ${pdfFile.name} (${(pdfFile.size / 1024).toFixed(1)} KB)`
                : 'Drag and drop your original certificate PDF here, or click to select'}
            </p>
            <p className="mt-1 text-[11px] text-slate-500">
              Unmodified .pdf only. SHA-256 will be computed directly from these exact bytes.
            </p>
            <label className="mt-3 inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50">
              <FileUp className="h-3.5 w-3.5" />
              Browse Original PDF
              <input
                type="file"
                accept=".pdf,application/pdf"
                className="hidden"
                onChange={(e) => handleFilePick(e.target.files?.[0])}
              />
            </label>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700">
              Additional Supporting Documents (Optional — Marks Card, ID Proof, PDF/PNG/JPG)
            </label>
            <input
              type="file"
              multiple
              accept=".pdf,.jpg,.jpeg,.png"
              onChange={(e) => setSupportFiles(Array.from(e.target.files || []))}
              className="mt-1.5 block w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border file:border-slate-300 file:bg-white file:px-3 file:py-1.5 file:text-xs file:font-semibold"
            />
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={() => setShowForm(false)}
              className="rounded-xl border border-slate-300 px-4 py-2 text-xs font-semibold text-slate-700"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {submitting ? 'Hashing & Submitting...' : 'Submit Legacy Verification Request'}
            </button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="h-36 animate-pulse rounded-2xl bg-slate-200/70" />
          <div className="h-36 animate-pulse rounded-2xl bg-slate-200/70" />
        </div>
      ) : requests.length === 0 ? (
        <EmptyState
          icon={FileUp}
          title="No Legacy Verification Requests Yet"
          description="Use Submit Legacy Certificate above to upload a pre-CertiChain credential for institutional validation."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-3 lg:col-span-5">
            {requests.map((r) => {
              const active = selectedReq?.id === r.id
              return (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => setSelectedReq(r)}
                  className={`w-full rounded-2xl border p-4 text-left transition ${
                    active
                      ? 'border-indigo-400 bg-indigo-50/40 shadow-xs'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-xs font-bold text-indigo-700">{r.request_code}</span>
                    <StatusBadge status={r.status} />
                  </div>
                  <p className="mt-2 text-sm font-bold text-slate-900">{r.claimed_degree_or_course}</p>
                  <p className="mt-0.5 text-xs text-slate-600">
                    {r.target_institution_name || r.claimed_institution_name} &bull; Class of {r.claimed_graduation_year}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-slate-500">Orig No: {r.original_certificate_number}</p>
                </button>
              )
            })}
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
                      {selectedReq.claimed_degree_or_course} ({selectedReq.claimed_department})
                    </h3>
                    <p className="text-xs text-slate-500">
                      {selectedReq.target_institution_name} &bull; Reg No: {selectedReq.claimed_registration_number} &bull;
                      Original No: {selectedReq.original_certificate_number}
                    </p>
                  </div>
                </div>

                {selectedReq.status === 'REJECTED' && (
                  <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-950">
                    <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                    <div>
                      <p className="font-bold">Institutional Rejection Reason</p>
                      <p className="mt-0.5">{selectedReq.rejection_reason}</p>
                    </div>
                  </div>
                )}

                {selectedReq.status === 'ADDITIONAL_INFORMATION_REQUIRED' && (
                  <form
                    onSubmit={handleAdditionalInfoSubmit}
                    className="rounded-xl border border-amber-200 bg-amber-50/80 p-4 space-y-3 text-xs text-amber-950"
                  >
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
                      <div>
                        <p className="font-bold">Institution Requested Additional Information</p>
                        <p className="mt-0.5">{selectedReq.additional_info_request_note}</p>
                      </div>
                    </div>
                    <textarea
                      rows={2}
                      value={addInfoNote}
                      onChange={(e) => setAddInfoNote(e.target.value)}
                      placeholder="Provide clarification or notes for the institution registrar..."
                      className="w-full rounded-xl border border-amber-300 bg-white px-3 py-2 text-xs text-slate-900"
                    />
                    <input
                      type="file"
                      multiple
                      accept=".pdf,.jpg,.jpeg,.png"
                      onChange={(e) => setAddInfoFiles(Array.from(e.target.files || []))}
                      className="block w-full text-xs text-slate-700"
                    />
                    <button
                      type="submit"
                      disabled={submittingAddInfo}
                      className="rounded-lg bg-amber-700 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-800 disabled:opacity-60"
                    >
                      {submittingAddInfo ? 'Submitting...' : 'Submit Requested Details'}
                    </button>
                  </form>
                )}

                {selectedReq.blockchain_tx_hash && (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-emerald-950 space-y-1">
                    <div className="flex items-center gap-1.5 font-bold">
                      <Blocks className="h-4 w-4 text-emerald-700" />
                      Blockchain Anchoring Confirmed
                    </div>
                    <p className="font-mono text-[11px] break-all">Tx Hash: {selectedReq.blockchain_tx_hash}</p>
                    <p className="text-[11px]">
                      Block #{selectedReq.blockchain_block_number || 'Pending'} &bull; Original SHA-256 preserved on-chain
                    </p>
                  </div>
                )}

                <div className="rounded-xl bg-slate-50 p-3.5 text-[11px] text-slate-600 space-y-1">
                  <p>
                    <strong>Original Unmodified PDF SHA-256:</strong>{' '}
                    <span className="font-mono break-all text-slate-900">{selectedReq.uploaded_pdf_hash_sha256}</span>
                  </p>
                </div>

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      handleOpenBlob(
                        `/legacy/requests/${selectedReq.id}/original-pdf`,
                        `Original Unmodified PDF (${selectedReq.request_code})`,
                        selectedReq.uploaded_pdf_filename || `${selectedReq.request_code}.pdf`,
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
                        'Original PDF',
                        selectedReq.uploaded_pdf_filename || `${selectedReq.request_code}_original.pdf`,
                        true,
                      )
                    }
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Download Original PDF
                  </button>

                  {selectedReq.has_verification_report && (
                    <button
                      type="button"
                      onClick={() =>
                        handleOpenBlob(
                          `/legacy/requests/${selectedReq.id}/report-pdf`,
                          'Digital Verification Report',
                          `${selectedReq.request_code}_verification_report.pdf`,
                          true,
                        )
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" />
                      Download Verification Report PDF
                    </button>
                  )}

                  {selectedReq.report_versions?.length > 0 && (
                    <div className="w-full pt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-600">
                      <span className="font-semibold">Preserved Report History:</span>
                      {selectedReq.report_versions.map((rv) => (
                        <button
                          key={rv.id}
                          type="button"
                          onClick={() =>
                            handleOpenBlob(
                              `/legacy/requests/${selectedReq.id}/report-versions/${rv.id}/download`,
                              `Verification Report v${rv.version_number}`,
                              `${selectedReq.request_code}_verification_report_v${rv.version_number}.pdf`,
                              true,
                            )
                          }
                          className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 font-mono font-semibold text-slate-700 hover:bg-slate-100"
                        >
                          v{rv.version_number} ({rv.verification_status_snapshot.slice(0, 14)})
                        </button>
                      ))}
                    </div>
                  )}

                  {selectedReq.qr_available && (
                    <button
                      type="button"
                      onClick={() => handleOpenQr(selectedReq)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100"
                    >
                      <QrCode className="h-3.5 w-3.5" />
                      Verification QR
                    </button>
                  )}

                  <Link
                    to={`/verify/${selectedReq.request_code}`}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                  >
                    <ExternalLink className="h-3.5 w-3.5" />
                    Public Verify Page
                  </Link>
                </div>

                {selectedReq.documents?.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">{t('panels.studentLegacyAttached')}</h4>
                    <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                      {selectedReq.documents.map((doc) => (
                        <div key={doc.id} className="flex items-center justify-between gap-3 px-3.5 py-2.5 text-xs">
                          <div className="flex items-center gap-2 min-w-0">
                            <FileText className="h-4 w-4 text-slate-400 shrink-0" />
                            <span className="truncate font-semibold text-slate-800">{doc.original_filename}</span>
                            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-600">
                              {doc.document_category}
                            </span>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              handleOpenBlob(
                                `/legacy/requests/${selectedReq.id}/documents/${doc.id}`,
                                doc.original_filename,
                                doc.original_filename,
                                false,
                                doc.mime_type?.startsWith('image/'),
                              )
                            }
                            className="font-semibold text-indigo-600 hover:underline shrink-0"
                          >
                            View
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-3">
                    Status &amp; Audit Timeline
                  </h4>
                  <ol className="space-y-3 border-l-2 border-indigo-200 pl-4">
                    {(selectedReq.audit_logs || []).map((log) => (
                      <li key={log.id} className="relative text-xs">
                        <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-indigo-600 ring-2 ring-white" />
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">
                            {log.action.replaceAll('_', ' ')} &bull;{' '}
                            <span className="text-indigo-700">{log.new_status}</span>
                          </span>
                          <span className="text-[11px] text-slate-400">
                            {new Date(log.created_at).toLocaleString()}
                          </span>
                        </div>
                        {log.remarks && <p className="mt-0.5 text-slate-600">{log.remarks}</p>}
                      </li>
                    ))}
                  </ol>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {previewModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <p className="text-sm font-bold text-slate-900">{previewModal.title}</p>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(previewModal.url)
                  setPreviewModal(null)
                }}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 bg-slate-100 p-4 overflow-auto flex items-center justify-center">
              {previewModal.isImage ? (
                <img src={previewModal.url} alt={previewModal.title} className="max-h-full object-contain" />
              ) : (
                <iframe src={previewModal.url} title={previewModal.title} className="h-full w-full rounded-lg bg-white" />
              )}
            </div>
          </div>
        </div>
      )}

      {qrModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl text-center space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">{t('panels.studentLegacyQrTitle')}</h3>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(qrModal.url)
                  setQrModal(null)
                }}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <img
              src={qrModal.url}
              alt="Legacy QR Code"
              className="mx-auto h-52 w-52 rounded-xl border border-slate-200 p-2"
            />
            <p className="font-mono text-xs font-semibold text-indigo-700">{qrModal.req.request_code}</p>
            <p className="text-[11px] text-slate-500">
              Original PDF stays unmodified; employers can verify via QR or download your separate Digital Verification
              Report.
            </p>
            <a
              href={qrModal.url}
              download={`${qrModal.req.request_code}_qr.png`}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              <CheckCircle2 className="h-4 w-4" />
              Download QR PNG
            </a>
          </div>
        </div>
      )}
    </div>
  )
}
