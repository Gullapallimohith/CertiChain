import { useCallback, useEffect, useState } from 'react'
import {
  LayoutDashboard,
  FileText,
  Users,
  History,
  ScrollText,
  Award,
  FileSpreadsheet,
  Upload,
  Eye,
  Download,
  UserPlus,
  Trash2,
  AlertTriangle,
  CheckCircle2,
  Clock,
  ShieldAlert,
  Wallet,
  X,
} from 'lucide-react'
import DashboardLayout from '../../layouts/DashboardLayout'
import StatCard from '../../components/common/StatCard'
import StatusBadge from '../../components/common/StatusBadge'
import EmptyState from '../../components/common/EmptyState'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import StudentManagementPanel from '../../components/institution/StudentManagementPanel'
import CertificateManagementPanel from '../../components/institution/CertificateManagementPanel'
import InstitutionBlockchainPanel from '../../components/institution/InstitutionBlockchainPanel'

const DOC_TYPES = [
  { value: 'REGISTRATION_CERTIFICATE', label: 'Registration Certificate' },
  { value: 'AFFILIATION_CERTIFICATE', label: 'University Affiliation Certificate' },
  { value: 'ACCREDITATION_DOCUMENT', label: 'Recognition / Accreditation Document' },
  { value: 'AUTHORIZATION_LETTER', label: 'Representative Authorization Letter' },
  { value: 'ADDITIONAL_SUPPORTING', label: 'Additional Supporting Document' },
]

export default function InstitutionDashboard() {
  const { user, refreshSession } = useAuth()
  const [activeTab, setActiveTab] = useState('overview')
  const [institution, setInstitution] = useState(null)
  const [documents, setDocuments] = useState([])
  const [representatives, setRepresentatives] = useState([])
  const [history, setHistory] = useState([])
  const [auditLogs, setAuditLogs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  const [uploadType, setUploadType] = useState('ADDITIONAL_SUPPORTING')
  const [uploading, setUploading] = useState(false)
  const [previewDoc, setPreviewDoc] = useState(null)

  const [repForm, setRepForm] = useState({ fullName: '', designation: '', officialEmail: '', phone: '' })
  const [inviteResult, setInviteResult] = useState(null)

  const [resubmitNotes, setResubmitNotes] = useState('')
  const [resubmitWebsite, setResubmitWebsite] = useState('')
  const [resubmitAccreditation, setResubmitAccreditation] = useState('')

  const loadAll = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [instRes, docsRes, repsRes, histRes, auditRes] = await Promise.all([
        api.get('/institutions/me'),
        api.get('/institutions/me/documents'),
        api.get('/institutions/me/representatives'),
        api.get('/institutions/me/verification-history'),
        api.get('/audit-logs/institution'),
      ])
      setInstitution(instRes.data)
      setResubmitWebsite(instRes.data.website_url || '')
      setResubmitAccreditation(instRes.data.accreditation_details || '')
      setDocuments(docsRes.data)
      setRepresentatives(repsRes.data)
      setHistory(histRes.data)
      setAuditLogs(auditRes.data)
    } catch (err) {
      setError(err.message || 'Failed to load institution workspace.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadAll()
  }, [loadAll])

  const handleUploadDoc = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setError('')
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('document_type', uploadType)
      fd.append('file', file)
      await api.post('/institutions/me/documents', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setToast(`Document "${file.name}" uploaded securely.`)
      await loadAll()
    } catch (err) {
      setError(err.message || 'Document upload failed.')
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const handleOpenDoc = async (doc, download = false) => {
    try {
      const blobUrl = await fetchProtectedBlobUrl(`/institutions/me/documents/${doc.id}?download=${download}`)
      if (download) {
        const a = document.createElement('a')
        a.href = blobUrl
        a.download = doc.original_filename
        a.click()
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
      } else {
        setPreviewDoc({ doc, url: blobUrl })
      }
    } catch (err) {
      setError(err.message || 'Failed to open document.')
    }
  }

  const handleInviteRep = async (e) => {
    e.preventDefault()
    setError('')
    setInviteResult(null)
    try {
      const { data } = await api.post('/institutions/me/representatives', {
        full_name: repForm.fullName.trim(),
        designation: repForm.designation.trim(),
        official_email: repForm.officialEmail.trim(),
        phone: repForm.phone.trim(),
      })
      setInviteResult(data)
      setRepForm({ fullName: '', designation: '', officialEmail: '', phone: '' })
      setToast('Authorized representative added.')
      await loadAll()
    } catch (err) {
      setError(err.message || 'Failed to add representative.')
    }
  }

  const handleToggleRep = async (rep) => {
    try {
      await api.patch(`/institutions/me/representatives/${rep.id}`, { is_active: !rep.is_active })
      await loadAll()
    } catch (err) {
      setError(err.message || 'Failed to update representative status.')
    }
  }

  const handleRemoveRep = async (repId) => {
    try {
      await api.delete(`/institutions/me/representatives/${repId}`)
      setToast('Representative removed.')
      await loadAll()
    } catch (err) {
      setError(err.message || 'Failed to remove representative.')
    }
  }

  const handleResubmit = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api.put('/institutions/me/resubmit', {
        website_url: resubmitWebsite.trim() || null,
        accreditation_details: resubmitAccreditation.trim() || null,
        resubmission_notes: resubmitNotes.trim(),
      })
      setResubmitNotes('')
      setToast('Application resubmitted to PENDING review.')
      await loadAll()
      await refreshSession()
    } catch (err) {
      setError(err.message || 'Resubmission failed.')
    }
  }

  const navItems = [
    { id: 'overview', label: 'Trust Profile & Status', icon: LayoutDashboard },
    { id: 'blockchain', label: 'Blockchain & Wallet', icon: Wallet },
    { id: 'students', label: 'Student Management', icon: Users },
    { id: 'certificates', label: 'Certificate Studio', icon: Award },
    { id: 'documents', label: 'Supporting Documents', icon: FileText, badge: documents.length },
    { id: 'representatives', label: 'Representatives', icon: Users, badge: representatives.length },
    { id: 'history', label: 'Verification Timeline', icon: History },
    { id: 'audit', label: 'Activity Logs', icon: ScrollText },
    { id: 'future', label: 'Bulk & Legacy (Phase 8+)', icon: FileSpreadsheet },
  ]

  const status = institution?.status || user.institutionStatus || 'PENDING'
  const canResubmit = status === 'REJECTED' || (status === 'UNDER_REVIEW' && institution?.correction_requested)

  return (
    <DashboardLayout
      roleTitle="Educational Institution"
      roleSubtitle={institution ? `${institution.name} (${institution.institution_code})` : 'Institution Portal'}
      navItems={navItems}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
    >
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

      {/* Status-Specific Interface Banner */}
      {!loading && institution && (
        <>
          {status === 'PENDING' && (
            <div className="flex items-start gap-3 rounded-2xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-950">
              <Clock className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
              <div>
                <p className="font-bold">Application Pending Super Admin Review</p>
                <p className="mt-0.5">
                  Your registration has been received. Certificate issuance remains disabled until an administrator
                  reviews and approves your institution.
                </p>
              </div>
            </div>
          )}

          {status === 'UNDER_REVIEW' && (
            <div className="flex items-start gap-3 rounded-2xl border border-sky-200 bg-sky-50 p-4 text-xs text-sky-950">
              <Clock className="mt-0.5 h-5 w-5 shrink-0 text-sky-700" />
              <div>
                <p className="font-bold">
                  {institution.correction_requested
                    ? 'Action Required: Additional Information / Corrections Requested'
                    : 'Application Currently Under Review'}
                </p>
                <p className="mt-0.5">
                  {institution.status_reason || 'A Super Admin is currently reviewing your dossier and documents.'}
                </p>
              </div>
            </div>
          )}

          {status === 'APPROVED' && (
            <div className="flex items-start gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-950">
              <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" />
              <div>
                <p className="font-bold">CertiChain-Approved Institution</p>
                <p className="mt-0.5">
                  Your institution is authorized on CertiChain for platform operations (certificate issuance modules
                  activate in Phases 5–7). Note: CertiChain approval does not represent government or statutory
                  accreditation.
                </p>
              </div>
            </div>
          )}

          {status === 'REJECTED' && (
            <div className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-950">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-rose-700" />
              <div>
                <p className="font-bold">Application Rejected — Corrections &amp; Resubmission Available</p>
                <p className="mt-0.5">
                  <strong>Administrator Remarks:</strong> {institution.status_reason || 'See verification history.'}
                </p>
              </div>
            </div>
          )}

          {status === 'SUSPENDED' && (
            <div className="flex items-start gap-3 rounded-2xl border border-orange-200 bg-orange-50 p-4 text-xs text-orange-950">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-orange-700" />
              <div>
                <p className="font-bold">Institution Suspended — New Certificate Issuance Disabled</p>
                <p className="mt-0.5">
                  <strong>Reason:</strong> {institution.status_reason || 'Compliance hold.'} Previously issued
                  certificates do <strong>not</strong> automatically become invalid while suspended.
                </p>
              </div>
            </div>
          )}
        </>
      )}

      {activeTab === 'overview' && (
        <div className="space-y-6">
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <StatCard title="Verification Status" value={status} icon={CheckCircle2} accent="indigo" />
            <StatCard title="Submitted Documents" value={documents.length} icon={FileText} accent="sky" />
            <StatCard title="Representatives" value={representatives.length} icon={Users} accent="emerald" />
            <StatCard
              title="Issuance Permission"
              value={institution?.can_issue_certificates ? 'Eligible' : 'Disabled'}
              subtitle="Phases 5–7 issuance modules"
              icon={Award}
              accent={institution?.can_issue_certificates ? 'emerald' : 'amber'}
            />
          </div>

          {institution && (
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">Institution Profile &amp; Account Information</h2>
                <StatusBadge status={institution.status} />
              </div>
              <dl className="grid gap-4 text-xs sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <dt className="text-slate-500">Institution Name</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">{institution.name}</dd>
                </div>
                <div>
                  <dt className="text-slate-500">Short Code / Registration No.</dt>
                  <dd className="mt-0.5 font-mono font-semibold text-slate-900">
                    {institution.institution_code} &bull; {institution.registration_number}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Type / Affiliation</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {institution.institution_type}
                    {institution.affiliated_university ? ` (${institution.affiliated_university})` : ''}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Official Email &amp; Phone</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {institution.official_email || user.email} &bull; {institution.contact_number || 'N/A'}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Address</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {[
                      institution.address_line,
                      institution.city,
                      institution.state,
                      institution.country,
                      institution.postal_code,
                    ]
                      .filter(Boolean)
                      .join(', ')}
                  </dd>
                </div>
                <div>
                  <dt className="text-slate-500">Signed-In Representative</dt>
                  <dd className="mt-0.5 font-semibold text-slate-900">
                    {user.fullName} ({user.email})
                  </dd>
                </div>
              </dl>
              <p className="border-t border-slate-100 pt-3 text-[11px] text-slate-500">
                {institution.authorization_note}
              </p>
            </div>
          )}

          {canResubmit && (
            <form
              onSubmit={handleResubmit}
              className="rounded-2xl border border-indigo-200 bg-white p-6 shadow-xs space-y-4"
            >
              <h2 className="text-base font-bold text-slate-900">Correct Details &amp; Resubmit Application</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Official Website</label>
                  <input
                    type="url"
                    value={resubmitWebsite}
                    onChange={(e) => setResubmitWebsite(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Accreditation Details</label>
                  <input
                    type="text"
                    value={resubmitAccreditation}
                    onChange={(e) => setResubmitAccreditation(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700">Resubmission Notes *</label>
                  <textarea
                    rows={3}
                    required
                    minLength={5}
                    value={resubmitNotes}
                    onChange={(e) => setResubmitNotes(e.target.value)}
                    placeholder="Describe updated documents or corrected registration details..."
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                  />
                </div>
              </div>
              <button
                type="submit"
                className="rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                Resubmit Application for Review
              </button>
            </form>
          )}
        </div>
      )}

      {activeTab === 'blockchain' && (
        <InstitutionBlockchainPanel
          institution={institution}
          onRefreshInstitution={loadAll}
          onError={setError}
          onToast={setToast}
        />
      )}

      {activeTab === 'students' && (
        <StudentManagementPanel onError={setError} onToast={setToast} />
      )}

      {activeTab === 'certificates' && (
        <CertificateManagementPanel
          isApproved={status === 'APPROVED'}
          institution={institution}
          onError={setError}
          onToast={setToast}
        />
      )}

      {activeTab === 'documents' && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <h2 className="text-base font-bold text-slate-900">Upload Supporting Document</h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">Document Type</label>
                <select
                  value={uploadType}
                  onChange={(e) => setUploadType(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  {DOC_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700">
                  <Upload className="h-4 w-4" />
                  {uploading ? 'Uploading...' : 'Select PDF / JPG / PNG (Max 10 MB)'}
                  <input
                    type="file"
                    accept=".pdf,.jpg,.jpeg,.png"
                    disabled={uploading}
                    className="hidden"
                    onChange={handleUploadDoc}
                  />
                </label>
              </div>
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
            <h3 className="text-sm font-bold text-slate-900">Submitted Documents</h3>
            {documents.length === 0 ? (
              <EmptyState
                icon={FileText}
                title="No Supporting Documents Yet"
                description="Upload your registration certificate, authorization letter, or affiliation proof above."
              />
            ) : (
              documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs"
                >
                  <div className="min-w-0">
                    <p className="truncate font-semibold text-slate-900">{doc.original_filename}</p>
                    <p className="text-[11px] text-slate-500">
                      {doc.document_type.replaceAll('_', ' ')} &bull; {(doc.file_size_bytes / 1024).toFixed(1)} KB
                      &bull; SHA-256: <span className="font-mono">{doc.file_hash_sha256.slice(0, 14)}...</span>
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => handleOpenDoc(doc, false)}
                      className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Preview
                    </button>
                    <button
                      type="button"
                      onClick={() => handleOpenDoc(doc, true)}
                      className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1.5 font-semibold text-white hover:bg-indigo-700"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Download
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {activeTab === 'representatives' && (
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="space-y-4 lg:col-span-7">
            <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
              <h2 className="text-base font-bold text-slate-900">Authorized Representatives</h2>
              {representatives.map((rep) => (
                <div
                  key={rep.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-semibold text-slate-900">{rep.full_name}</span>
                      {rep.is_primary && (
                        <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-bold text-indigo-700">
                          PRIMARY
                        </span>
                      )}
                      <StatusBadge status={rep.is_active ? rep.invitation_status : 'SUSPENDED'} />
                    </div>
                    <p className="mt-1 text-slate-600">
                      {rep.designation} &bull; {rep.official_email} &bull; {rep.phone}
                    </p>
                  </div>
                  {!rep.is_primary && (
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleToggleRep(rep)}
                        className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        {rep.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRemoveRep(rep.id)}
                        className="rounded-lg p-1.5 text-rose-600 hover:bg-rose-50"
                        aria-label="Remove representative"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-5">
            <form
              onSubmit={handleInviteRep}
              className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4"
            >
              <div className="flex items-center gap-2">
                <UserPlus className="h-5 w-5 text-indigo-600" />
                <h3 className="text-base font-bold text-slate-900">Invite Representative</h3>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Full Name</label>
                <input
                  type="text"
                  required
                  value={repForm.fullName}
                  onChange={(e) => setRepForm((f) => ({ ...f, fullName: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Designation</label>
                <input
                  type="text"
                  required
                  value={repForm.designation}
                  onChange={(e) => setRepForm((f) => ({ ...f, designation: e.target.value }))}
                  placeholder="Controller of Examinations"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Official Email</label>
                <input
                  type="email"
                  required
                  value={repForm.officialEmail}
                  onChange={(e) => setRepForm((f) => ({ ...f, officialEmail: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Contact Phone</label>
                <input
                  type="tel"
                  required
                  value={repForm.phone}
                  onChange={(e) => setRepForm((f) => ({ ...f, phone: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                className="w-full rounded-xl bg-indigo-600 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                Create Invitation
              </button>

              {inviteResult?.activation_token && (
                <div className="rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950 space-y-1">
                  <p className="font-semibold">SMTP Not Configured — One-Time Activation Token:</p>
                  <p className="break-all font-mono text-[11px]">{inviteResult.activation_token}</p>
                  <p className="text-[11px]">
                    Share <code>/accept-invite?token=...</code> with the representative to activate their account.
                  </p>
                </div>
              )}
            </form>
          </div>
        </div>
      )}

      {activeTab === 'history' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
          <h2 className="text-base font-bold text-slate-900">Verification History</h2>
          {history.length === 0 ? (
            <p className="text-xs text-slate-500">No verification events recorded yet.</p>
          ) : (
            history.map((item) => (
              <div key={item.id} className="border-l-2 border-indigo-300 pl-4 text-xs">
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-semibold text-slate-900">
                    {item.previous_status} &rarr; {item.new_status} ({item.action_type})
                  </span>
                  <span className="text-slate-400">{new Date(item.created_at).toLocaleString()}</span>
                </div>
                <p className="text-slate-600">Actor: {item.actor_name || 'System'}</p>
                {item.remarks && <p className="mt-0.5 text-slate-500">{item.remarks}</p>}
              </div>
            ))
          )}
        </div>
      )}

      {activeTab === 'audit' && (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-3">
          <h2 className="text-base font-bold text-slate-900">Institution Activity Logs</h2>
          {auditLogs.map((log) => (
            <div key={log.id} className="rounded-xl border border-slate-200 p-3 text-xs">
              <div className="flex justify-between">
                <span className="font-mono font-semibold text-indigo-700">{log.action}</span>
                <span className="text-slate-400">{new Date(log.created_at).toLocaleString()}</span>
              </div>
              {log.metadata_json && (
                <p className="mt-1 font-mono text-[11px] text-slate-500">{JSON.stringify(log.metadata_json)}</p>
              )}
            </div>
          ))}
        </div>
      )}

      {activeTab === 'future' && (
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-6 space-y-2">
            <div className="flex items-center gap-2 text-amber-900 font-bold text-sm">
              <Award className="h-4 w-4" />
              On-Chain Certificate Anchoring (Phase 6 &amp; 7)
            </div>
            <p className="text-xs text-amber-900">
              Your generated PDFs and SHA-256 hashes are ready in Certificate Studio. Solidity smart contract
              registration via MetaMask activates in Phases 6–7.
            </p>
          </div>
          <div className="rounded-2xl border border-amber-200 bg-amber-50/60 p-6 space-y-2">
            <div className="flex items-center gap-2 text-amber-900 font-bold text-sm">
              <FileSpreadsheet className="h-4 w-4" />
              Legacy Reviews &amp; Bulk Certificate Issuance (Phase 8 &amp; 9)
            </div>
            <p className="text-xs text-amber-900">
              Manual review of pre-CertiChain legacy certificates and bulk Excel certificate issuance arrive in Phases
              8–9.
            </p>
          </div>
        </div>
      )}

      {previewDoc && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[85vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <p className="text-sm font-bold text-slate-900">{previewDoc.doc.original_filename}</p>
                <p className="text-xs text-slate-500">{previewDoc.doc.mime_type}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(previewDoc.url)
                  setPreviewDoc(null)
                }}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 bg-slate-100 p-4 overflow-auto flex items-center justify-center">
              {previewDoc.doc.mime_type.startsWith('image/') ? (
                <img src={previewDoc.url} alt={previewDoc.doc.original_filename} className="max-h-full object-contain" />
              ) : (
                <iframe src={previewDoc.url} title={previewDoc.doc.original_filename} className="h-full w-full rounded-lg bg-white" />
              )}
            </div>
          </div>
        </div>
      )}
    </DashboardLayout>
  )
}
