import { useCallback, useEffect, useState } from 'react'
import {
  Award,
  FileCheck2,
  Eye,
  Download,
  QrCode,
  ShieldCheck,
  RefreshCw,
  Upload,
  CheckCircle2,
  Clock,
  Blocks,
  X,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import StatCard from '../common/StatCard'
import StatusBadge from '../common/StatusBadge'
import EmptyState from '../common/EmptyState'
import TransactionDetailsModal from '../blockchain/TransactionDetailsModal'
import api, { fetchProtectedBlobUrl } from '../../services/api'
import { submitRegisterCertificateTx } from '../../services/blockchainService'

const CERT_TYPES = [
  { value: 'DEGREE', label: 'Degree Certificate' },
  { value: 'PROVISIONAL', label: 'Provisional Certificate' },
  { value: 'COURSE_COMPLETION', label: 'Course Completion Certificate' },
  { value: 'DIPLOMA', label: 'Diploma Certificate' },
  { value: 'INTERNSHIP', label: 'Internship Certificate' },
  { value: 'PARTICIPATION', label: 'Participation Certificate' },
  { value: 'ACHIEVEMENT', label: 'Achievement Certificate' },
  { value: 'ACADEMIC_TRANSCRIPT', label: 'Academic Transcript' },
  { value: 'CUSTOM', label: 'Custom Certificate' },
]

export default function CertificateManagementPanel({ isApproved, institution, onError, onToast }) {
  const { t } = useTranslation('dashboards')
  const [subTab, setSubTab] = useState('registry')
  const [templates, setTemplates] = useState([])
  const [students, setStudents] = useState([])
  const [registry, setRegistry] = useState({ items: [], total: 0, page: 1, page_size: 8, stats: {} })
  const [transactions, setTransactions] = useState([])
  const [selectedTx, setSelectedTx] = useState(null)
  const [registeringId, setRegisteringId] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)

  const [form, setForm] = useState({
    student_id: '',
    certificate_type: 'DEGREE',
    certificate_title: 'Bachelor of Technology',
    degree_or_course: '',
    department: '',
    graduation_year: new Date().getFullYear(),
    issue_date: new Date().toISOString().slice(0, 10),
    signatory_name: 'Prof. Rajesh Menon',
    signatory_designation: 'Registrar',
    achievement_details: '',
    template_id: 'classic_university',
    orientation: 'landscape',
    accent_color: '#1E3A8A',
  })
  const [creating, setCreating] = useState(false)
  const [previewPdf, setPreviewPdf] = useState(null)
  const [qrModal, setQrModal] = useState(null)
  const [integrityResult, setIntegrityResult] = useState(null)
  const [replaceTarget, setReplaceTarget] = useState(null)
  const [replaceReason, setReplaceReason] = useState('')

  const loadData = useCallback(async () => {
    setLoading(true)
    try {
      const params = { page, page_size: 8 }
      if (statusFilter) params.status = statusFilter
      if (search.trim()) params.search = search.trim()

      const [tplRes, stuRes, certRes, txRes] = await Promise.all([
        api.get('/certificates/templates'),
        api.get('/students'),
        api.get('/certificates/manage', { params }),
        api.get('/blockchain/transactions').catch(() => ({ data: [] })),
      ])
      setTemplates(tplRes.data || [])
      setStudents(stuRes.data || [])
      setRegistry(certRes.data || { items: [], total: 0, stats: {} })
      setTransactions(txRes.data || [])
    } catch (err) {
      onError(err.message || 'Failed to load certificate workspace.')
    } finally {
      setLoading(false)
    }
  }, [page, statusFilter, search, onError])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleStudentSelect = (stuId) => {
    const stu = students.find((s) => s.id === stuId)
    setForm((f) => ({
      ...f,
      student_id: stuId,
      degree_or_course: stu ? stu.program : f.degree_or_course,
      department: stu ? stu.department : f.department,
      graduation_year: stu?.graduation_year || f.graduation_year,
    }))
  }

  const handleCreate = async (finalizeImmediately) => {
    if (!form.student_id) {
      onError('Please select a student from your institution directory.')
      return
    }
    onError('')
    setCreating(true)
    try {
      const { data } = await api.post('/certificates', {
        ...form,
        graduation_year: Number(form.graduation_year),
        achievement_details: form.achievement_details.trim() || null,
        finalize_immediately: finalizeImmediately,
      })
      onToast(
        finalizeImmediately
          ? `Generated PDF & SHA-256 for ${data.certificate_code}.`
          : `Saved draft ${data.certificate_code}.`,
      )
      setSubTab('registry')
      await loadData()
    } catch (err) {
      onError(err.message || 'Certificate creation failed.')
    } finally {
      setCreating(false)
    }
  }

  const handleFinalizeDraft = async (cert) => {
    try {
      const { data } = await api.post(`/certificates/${cert.id}/generate`)
      onToast(`Finalized ${data.certificate_code} (SHA-256 computed).`)
      await loadData()
    } catch (err) {
      onError(err.message || 'Failed to finalize draft.')
    }
  }

  const handleOpenPdf = async (cert, download = false) => {
    try {
      const endpoint = download ? `/certificates/${cert.id}/download` : `/certificates/${cert.id}/preview`
      const blobUrl = await fetchProtectedBlobUrl(endpoint)
      if (download) {
        const a = document.createElement('a')
        a.href = blobUrl
        a.download = `${cert.certificate_code}.pdf`
        a.click()
        setTimeout(() => URL.revokeObjectURL(blobUrl), 1000)
        await loadData()
      } else {
        setPreviewPdf({ cert, url: blobUrl })
      }
    } catch (err) {
      onError(err.message || 'Failed to load PDF.')
    }
  }

  const handleOpenQr = async (cert) => {
    try {
      const blobUrl = await fetchProtectedBlobUrl(`/certificates/${cert.id}/qr`)
      setQrModal({ cert, url: blobUrl })
    } catch (err) {
      onError(err.message || 'Failed to load QR code.')
    }
  }

  const handleIntegrityCheck = async (cert, file) => {
    if (!file) return
    try {
      const fd = new FormData()
      fd.append('file', file)
      const { data } = await api.post(`/certificates/${cert.id}/verify-integrity`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setIntegrityResult(data)
    } catch (err) {
      onError(err.message || 'Integrity check failed.')
    }
  }

  const handleBrandingUpload = async (assetType, file) => {
    if (!file) return
    try {
      const fd = new FormData()
      fd.append('file', file)
      await api.post(`/institutions/me/branding/${assetType}`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      onToast(`Uploaded institution ${assetType} image.`)
    } catch (err) {
      onError(err.message || `Failed to upload ${assetType}.`)
    }
  }

  const handleReplace = async (e) => {
    e.preventDefault()
    if (!replaceTarget) return
    try {
      const { data } = await api.post(`/certificates/${replaceTarget.id}/replace`, {
        replacement_reason: replaceReason.trim(),
      })
      onToast(`Created replacement version ${data.certificate_code} (v${data.version}).`)
      setReplaceTarget(null)
      setReplaceReason('')
      await loadData()
    } catch (err) {
      onError(err.message || 'Certificate replacement failed.')
    }
  }

  const handleRegisterOnChain = async (cert) => {
    setRegisteringId(cert.id)
    try {
      const { data: prep } = await api.post(`/blockchain/certificates/${cert.id}/prepare`)
      const { txHash, senderWallet } = await submitRegisterCertificateTx({
        contractAddress: prep.contract_address,
        abi: prep.abi,
        certificateIdBytes32: prep.on_chain_certificate_id,
        documentHashBytes32: prep.document_hash_bytes32,
        expectedChainId: prep.chain_id,
        expectedSender: prep.issuer_wallet,
      })
      const { data: txRec } = await api.post(`/blockchain/certificates/${cert.id}/submit-tx`, {
        tx_hash: txHash,
        sender_wallet: senderWallet,
      })
      setSelectedTx(txRec)
      onToast(
        txRec.status === 'CONFIRMED'
          ? `${cert.certificate_code} confirmed on-chain at Block #${txRec.block_number}.`
          : `Transaction submitted (${txRec.tx_hash}); awaiting confirmations.`,
      )
      await loadData()
    } catch (err) {
      onError(err.message || 'Blockchain registration failed.')
    } finally {
      setRegisteringId('')
    }
  }

  const stats = registry.stats || {}
  const canSubmitChain =
    isApproved &&
    institution?.wallet_verified &&
    institution?.blockchain_authorized &&
    !institution?.blockchain_suspended

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <StatCard
          title="Generated PDFs"
          value={stats.generated_certificates ?? 0}
          icon={CheckCircle2}
          accent="indigo"
        />
        <StatCard
          title="Awaiting Blockchain"
          value={stats.pending_blockchain_registration ?? 0}
          icon={Clock}
          accent="amber"
        />
        <StatCard
          title="Confirming Tx"
          value={stats.confirming_transactions ?? 0}
          icon={RefreshCw}
          accent="sky"
        />
        <StatCard
          title="On-Chain Registered"
          value={stats.blockchain_registered ?? 0}
          icon={Blocks}
          accent="emerald"
        />
        <StatCard title="Failed Txs" value={stats.failed_transactions ?? 0} icon={Award} accent="rose" />
        <StatCard
          title="Reconciliation"
          value={stats.reconciliation_required ?? 0}
          icon={ShieldCheck}
          accent="amber"
        />
      </div>

      {!canSubmitChain && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-950">
          <strong>Blockchain Registration Gate:</strong>{' '}
          {!isApproved
            ? 'Institution must be APPROVED in Trust Management.'
            : !institution?.wallet_verified
              ? 'Verify your wallet ownership in the Blockchain & Wallet tab.'
              : institution?.blockchain_suspended
                ? 'Institution blockchain wallet is suspended.'
                : 'Super Admin must authorize your verified wallet on CertificateRegistry before registering certificates.'}
        </div>
      )}

      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setSubTab('registry')}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold ${
            subTab === 'registry'
              ? 'bg-indigo-600 text-white'
              : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50'
          }`}
        >
          <FileCheck2 className="h-4 w-4" />
          Generated Certificates &amp; Drafts
        </button>
        <button
          type="button"
          disabled={!isApproved}
          onClick={() => setSubTab('create')}
          className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-semibold disabled:cursor-not-allowed disabled:opacity-50 ${
            subTab === 'create'
              ? 'bg-indigo-600 text-white'
              : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50'
          }`}
        >
          <Award className="h-4 w-4" />
          Create &amp; Templates
        </button>
      </div>

      {integrityResult && (
        <div
          className={`flex items-start justify-between gap-4 rounded-xl border p-4 text-xs ${
            integrityResult.integrity_valid
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-rose-200 bg-rose-50 text-rose-900'
          }`}
        >
          <div className="space-y-1">
            <p className="font-bold">
              SHA-256 Integrity Check ({integrityResult.certificate_code}): {integrityResult.message}
            </p>
            <p className="font-mono text-[11px]">Expected: {integrityResult.expected_hash_sha256}</p>
            <p className="font-mono text-[11px]">Computed: {integrityResult.computed_hash_sha256}</p>
          </div>
          <button type="button" onClick={() => setIntegrityResult(null)}>
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      {subTab === 'create' && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-700">
              {t('panels.certTemplateStep')}
            </h3>
            <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-5">
              {templates.map((tpl) => (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() =>
                    setForm((f) => ({
                      ...f,
                      template_id: tpl.id,
                      accent_color: tpl.default_accent_color,
                    }))
                  }
                  className={`rounded-xl border p-3.5 text-left transition ${
                    form.template_id === tpl.id
                      ? 'border-indigo-600 bg-indigo-50/70 ring-1 ring-indigo-600'
                      : 'border-slate-200 hover:bg-slate-50'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span
                      className="h-3 w-3 rounded-full"
                      style={{ backgroundColor: tpl.default_accent_color }}
                    />
                    <span className="font-mono text-[10px] text-slate-400">{tpl.version}</span>
                  </div>
                  <p className="mt-2 text-xs font-bold text-slate-900">{tpl.name}</p>
                  <p className="mt-1 text-[11px] text-slate-500">{tpl.description}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
            <h3 className="text-sm font-bold uppercase tracking-wider text-slate-700">
              {t('panels.certDetailsStep')}
            </h3>
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700">Select Student *</label>
                <select
                  value={form.student_id}
                  onChange={(e) => handleStudentSelect(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  <option value="">-- Choose enrolled student --</option>
                  {students.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.full_name} ({s.registration_number}) — {s.program}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Certificate Type *</label>
                <select
                  value={form.certificate_type}
                  onChange={(e) => setForm((f) => ({ ...f, certificate_type: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                >
                  {CERT_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Certificate Title *</label>
                <input
                  type="text"
                  value={form.certificate_title}
                  onChange={(e) => setForm((f) => ({ ...f, certificate_title: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Degree / Course Name *</label>
                <input
                  type="text"
                  value={form.degree_or_course}
                  onChange={(e) => setForm((f) => ({ ...f, degree_or_course: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Department *</label>
                <input
                  type="text"
                  value={form.department}
                  onChange={(e) => setForm((f) => ({ ...f, department: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Graduation Year *</label>
                <input
                  type="number"
                  value={form.graduation_year}
                  onChange={(e) => setForm((f) => ({ ...f, graduation_year: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Issue Date *</label>
                <input
                  type="date"
                  value={form.issue_date}
                  onChange={(e) => setForm((f) => ({ ...f, issue_date: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Orientation</label>
                  <select
                    value={form.orientation}
                    onChange={(e) => setForm((f) => ({ ...f, orientation: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-2.5 py-2 text-xs"
                  >
                    <option value="landscape">A4 Landscape</option>
                    <option value="portrait">A4 Portrait</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700">Accent Color</label>
                  <input
                    type="color"
                    value={form.accent_color}
                    onChange={(e) => setForm((f) => ({ ...f, accent_color: e.target.value }))}
                    className="mt-1 h-9 w-full cursor-pointer rounded-xl border border-slate-300 p-1"
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Authorized Signatory Name *</label>
                <input
                  type="text"
                  value={form.signatory_name}
                  onChange={(e) => setForm((f) => ({ ...f, signatory_name: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Signatory Designation *</label>
                <input
                  type="text"
                  value={form.signatory_designation}
                  onChange={(e) => setForm((f) => ({ ...f, signatory_designation: e.target.value }))}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">Achievement / Honors (Optional)</label>
                <input
                  type="text"
                  value={form.achievement_details}
                  onChange={(e) => setForm((f) => ({ ...f, achievement_details: e.target.value }))}
                  placeholder="First Class with Distinction"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-3 text-xs">
              {['logo', 'seal', 'signature'].map((asset) => (
                <label
                  key={asset}
                  className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-200 bg-white px-3 py-2 hover:border-indigo-400"
                >
                  <span className="font-semibold capitalize text-slate-700">Upload {asset} (PNG/JPG)</span>
                  <Upload className="h-4 w-4 text-indigo-600" />
                  <input
                    type="file"
                    accept=".png,.jpg,.jpeg"
                    className="hidden"
                    onChange={(e) => handleBrandingUpload(asset, e.target.files?.[0])}
                  />
                </label>
              ))}
              <p className="sm:col-span-3 text-[11px] text-slate-500">
                Note: Uploaded signatory signature images are visual renderings only—not cryptographic digital
                signatures.
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={creating || !isApproved}
                onClick={() => handleCreate(false)}
                className="rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-xs font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
              >
                Save as Draft
              </button>
              <button
                type="button"
                disabled={creating || !isApproved}
                onClick={() => handleCreate(true)}
                className="rounded-xl bg-indigo-600 px-6 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
              >
                {creating ? 'Generating PDF...' : 'Generate Final PDF + QR + SHA-256'}
              </button>
            </div>
          </div>
        </div>
      )}

      {subTab === 'registry' && (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-3 rounded-2xl border border-slate-200 bg-white p-4">
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setPage(1)
              }}
              placeholder="Search Certificate ID, student name, or course..."
              className="flex-1 rounded-xl border border-slate-200 px-3.5 py-2 text-xs"
            />
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value)
                setPage(1)
              }}
              className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
            >
              <option value="">All Statuses</option>
              <option value="DRAFT">Draft</option>
              <option value="PENDING_BLOCKCHAIN_REGISTRATION">Blockchain Registration Pending</option>
              <option value="BLOCKCHAIN_REGISTERED">Blockchain Registered</option>
              <option value="REVOKED">Revoked</option>
            </select>
          </div>

          <div className="overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-xs">
            <table className="min-w-full divide-y divide-slate-200 text-left text-xs">
              <thead className="bg-slate-50 font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-3">Certificate ID</th>
                  <th className="px-4 py-3">Student &amp; Program</th>
                  <th className="px-4 py-3">Template / SHA-256</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loading ? (
                  <tr>
                    <td colSpan={5} className="p-6 text-center text-slate-400">
                      Loading certificates...
                    </td>
                  </tr>
                ) : registry.items.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="p-6">
                      <EmptyState
                        icon={Award}
                        title="No Certificates Created Yet"
                        description="Create a certificate draft or generate a finalized PDF from the Create & Templates tab."
                      />
                    </td>
                  </tr>
                ) : (
                  registry.items.map((cert) => (
                    <tr key={cert.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <p className="font-mono font-bold text-indigo-700">{cert.certificate_code}</p>
                        <p className="text-[11px] text-slate-400">v{cert.version}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="font-semibold text-slate-900">{cert.student_name}</p>
                        <p className="text-slate-600">{cert.degree_or_course}</p>
                      </td>
                      <td className="px-4 py-3">
                        <p className="text-slate-700">
                          {cert.template_id} ({cert.orientation})
                        </p>
                        <p className="font-mono text-[10px] text-slate-500">
                          {cert.status === 'DRAFT' ? 'Not finalized' : `${cert.document_hash_sha256.slice(0, 16)}...`}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        <StatusBadge status={cert.status} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <div className="inline-flex flex-wrap justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleOpenPdf(cert, false)}
                            className="rounded-lg border border-slate-200 px-2 py-1 font-semibold text-slate-700 hover:bg-slate-100"
                            title="Preview PDF"
                          >
                            <Eye className="h-3.5 w-3.5" />
                          </button>
                          {cert.status === 'DRAFT' ? (
                            <button
                              type="button"
                              disabled={!isApproved}
                              onClick={() => handleFinalizeDraft(cert)}
                              className="rounded-lg bg-emerald-600 px-2.5 py-1 font-semibold text-white hover:bg-emerald-700 disabled:bg-slate-300"
                            >
                              Finalize PDF
                            </button>
                          ) : (
                            <>
                              <button
                                type="button"
                                onClick={() => handleOpenPdf(cert, true)}
                                className="rounded-lg bg-indigo-600 px-2 py-1 font-semibold text-white hover:bg-indigo-700"
                                title="Download PDF"
                              >
                                <Download className="h-3.5 w-3.5" />
                              </button>
                              <button
                                type="button"
                                onClick={() => handleOpenQr(cert)}
                                className="rounded-lg border border-slate-200 px-2 py-1 text-slate-700 hover:bg-slate-100"
                                title="View QR Code"
                              >
                                <QrCode className="h-3.5 w-3.5" />
                              </button>
                              <label
                                className="cursor-pointer rounded-lg border border-slate-200 px-2 py-1 text-slate-700 hover:bg-slate-100"
                                title="Verify PDF SHA-256 Integrity"
                              >
                                <ShieldCheck className="h-3.5 w-3.5" />
                                <input
                                  type="file"
                                  accept=".pdf"
                                  className="hidden"
                                  onChange={(e) => {
                                    handleIntegrityCheck(cert, e.target.files?.[0])
                                    e.target.value = ''
                                  }}
                                />
                              </label>
                              {!cert.is_superseded && isApproved && (
                                <button
                                  type="button"
                                  onClick={() => setReplaceTarget(cert)}
                                  className="rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 text-amber-800 hover:bg-amber-100"
                                  title="Controlled Replacement"
                                >
                                  <RefreshCw className="h-3.5 w-3.5" />
                                </button>
                              )}
                              {(cert.status === 'PENDING_BLOCKCHAIN_REGISTRATION' || cert.status === 'GENERATED') &&
                                !cert.reconciliation_required && (
                                  <button
                                    type="button"
                                    disabled={!canSubmitChain || registeringId === cert.id}
                                    onClick={() => handleRegisterOnChain(cert)}
                                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2.5 py-1 font-semibold text-white hover:bg-emerald-700 disabled:bg-slate-300"
                                    title={
                                      canSubmitChain
                                        ? 'Register Certificate Hash on Blockchain'
                                        : 'Verify & authorize wallet before registering on blockchain'
                                    }
                                  >
                                    <Blocks className="h-3.5 w-3.5" />
                                    {registeringId === cert.id ? 'Signing...' : 'Register On-Chain'}
                                  </button>
                                )}
                              {cert.blockchain_tx_hash && (
                                <button
                                  type="button"
                                  onClick={() => {
                                    const txObj = transactions.find(
                                      (t) => t.certificate_id === cert.id || t.tx_hash === cert.blockchain_tx_hash,
                                    )
                                    setSelectedTx(
                                      txObj || {
                                        tx_hash: cert.blockchain_tx_hash,
                                        transaction_type: 'REGISTER_CERTIFICATE',
                                        chain_id: cert.blockchain_chain_id || 31337,
                                        network_name: cert.blockchain_network || 'local',
                                        contract_address: cert.blockchain_contract_address || '',
                                        sender_wallet: cert.issuer_wallet_address || '',
                                        block_number: cert.blockchain_block_number,
                                        confirmation_count: 1,
                                        required_confirmations: 1,
                                        status: 'CONFIRMED',
                                        submitted_at: cert.blockchain_registered_at,
                                        confirmed_at: cert.blockchain_registered_at,
                                      },
                                    )
                                  }}
                                  className="rounded-lg border border-emerald-200 bg-emerald-50 px-2 py-1 font-semibold text-emerald-800"
                                  title="Inspect Blockchain Transaction"
                                >
                                  Tx
                                </button>
                              )}
                            </>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {previewPdf && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/70 p-4">
          <div className="flex h-[88vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <div>
                <p className="text-sm font-bold text-slate-900">{previewPdf.cert.certificate_code}</p>
                <p className="text-xs text-slate-500">{previewPdf.cert.degree_or_course}</p>
              </div>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(previewPdf.url)
                  setPreviewPdf(null)
                }}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            <div className="flex-1 bg-slate-100 p-4">
              <iframe src={previewPdf.url} title={previewPdf.cert.certificate_code} className="h-full w-full rounded-lg bg-white" />
            </div>
          </div>
        </div>
      )}

      {qrModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4">
          <div className="w-full max-w-sm rounded-2xl bg-white p-6 text-center shadow-xl space-y-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold text-indigo-700">{qrModal.cert.certificate_code}</span>
              <button
                type="button"
                onClick={() => {
                  URL.revokeObjectURL(qrModal.url)
                  setQrModal(null)
                }}
              >
                <X className="h-4 w-4 text-slate-500" />
              </button>
            </div>
            <img src={qrModal.url} alt="Certificate QR" className="mx-auto h-52 w-52 rounded-xl border p-2" />
            <p className="break-all font-mono text-[11px] text-slate-500">{qrModal.cert.verification_url}</p>
            <a
              href={qrModal.url}
              download={`${qrModal.cert.certificate_code}_qr.png`}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white"
            >
              <Download className="h-3.5 w-3.5" />
              Download QR PNG
            </a>
          </div>
        </div>
      )}

      {replaceTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <form onSubmit={handleReplace} className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl space-y-4">
            <h3 className="text-base font-bold text-slate-900">
              Controlled Replacement for {replaceTarget.certificate_code}
            </h3>
            <p className="text-xs text-slate-600">
              Creates a new versioned certificate (v{replaceTarget.version + 1}) without overwriting the original
              immutable PDF or hash.
            </p>
            <textarea
              rows={3}
              required
              minLength={5}
              value={replaceReason}
              onChange={(e) => setReplaceReason(e.target.value)}
              placeholder="Reason for replacement..."
              className="w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
            />
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setReplaceTarget(null)}
                className="rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold"
              >
                Cancel
              </button>
              <button type="submit" className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white">
                Create Replacement
              </button>
            </div>
          </form>
        </div>
      )}
      <TransactionDetailsModal tx={selectedTx} onClose={() => setSelectedTx(null)} />
    </div>
  )
}
