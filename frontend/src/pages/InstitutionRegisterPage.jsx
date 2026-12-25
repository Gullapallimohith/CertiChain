import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Building2,
  Upload,
  ShieldAlert,
  AlertCircle,
  CheckCircle2,
  FileText,
  Trash2,
  ArrowRight,
  ArrowLeft,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import { useAuth } from '../context/AuthContext'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'

const MAX_BYTES = 10 * 1024 * 1024
const ALLOWED_EXTS = ['.pdf', '.jpg', '.jpeg', '.png']

export default function InstitutionRegisterPage() {
  const { t } = useTranslation(['auth', 'common'])
  const { registerInstitution } = useAuth()
  const [step, setStep] = useState(1)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [submittedSummary, setSubmittedSummary] = useState(null)

  const stepsList = t('auth:instRegister.steps', { returnObjects: true }) || [
    { id: 1, title: 'Institution Info' },
    { id: 2, title: 'Address' },
    { id: 3, title: 'Representative' },
    { id: 4, title: 'Documents & Submit' },
  ]
  const docTypeOptions = [
    'REGISTRATION_CERTIFICATE',
    'AFFILIATION_CERTIFICATE',
    'ACCREDITATION_DOCUMENT',
    'AUTHORIZATION_LETTER',
    'ADDITIONAL_SUPPORTING',
  ].map((value) => ({
    value,
    label: t(`auth:instRegister.fields.docTypes.${value}`),
  }))

  const [form, setForm] = useState({
    institutionName: '',
    institutionCode: '',
    institutionType: 'University',
    affiliatedUniversity: '',
    yearOfEstablishment: '',
    websiteUrl: '',
    officialDomain: '',
    officialEmail: '',
    contactNumber: '',
    registrationNumber: '',
    accreditationDetails: '',
    addressLine: '',
    city: '',
    state: '',
    country: 'India',
    postalCode: '',
    repFullName: '',
    repDesignation: 'Registrar',
    repEmail: '',
    repPhone: '',
    password: '',
    confirmPassword: '',
    disclaimerAccepted: false,
  })

  const [docType, setDocType] = useState('REGISTRATION_CERTIFICATE')
  const [queuedDocs, setQueuedDocs] = useState([])

  const validateStep = (currentStep) => {
    setError('')
    if (currentStep === 1) {
      if (
        !form.institutionName.trim() ||
        !form.institutionCode.trim() ||
        !form.registrationNumber.trim() ||
        !form.officialDomain.trim()
      ) {
        setError(t('auth:instRegister.validation.step1Required'))
        return false
      }
    }
    if (currentStep === 2) {
      if (!form.addressLine.trim() || !form.city.trim() || !form.state.trim() || !form.country.trim()) {
        setError(t('auth:instRegister.validation.step2Required'))
        return false
      }
    }
    if (currentStep === 3) {
      if (!form.repFullName.trim() || !form.repDesignation.trim() || !form.repEmail.trim() || !form.repPhone.trim()) {
        setError(t('auth:instRegister.validation.step3Required'))
        return false
      }
      if (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password)) {
        setError(t('auth:instRegister.validation.weakPassword'))
        return false
      }
      if (form.password !== form.confirmPassword) {
        setError(t('auth:instRegister.validation.passwordMismatch'))
        return false
      }
    }
    return true
  }

  const handleNext = () => {
    if (validateStep(step)) {
      setStep((s) => Math.min(4, s + 1))
    }
  }

  const handleFileSelect = (e) => {
    setError('')
    const files = Array.from(e.target.files || [])
    for (const file of files) {
      const lower = file.name.toLowerCase()
      const hasValidExt = ALLOWED_EXTS.some((ext) => lower.endsWith(ext))
      if (!hasValidExt) {
        setError(t('auth:instRegister.validation.unsupportedFile'))
        return
      }
      if (file.size === 0 || file.size > MAX_BYTES) {
        setError(t('auth:instRegister.validation.fileTooLarge'))
        return
      }
      const previewUrl = URL.createObjectURL(file)
      setQueuedDocs((prev) => [
        ...prev,
        { id: `${Date.now()}-${Math.random()}`, file, documentType: docType, previewUrl },
      ])
    }
    e.target.value = ''
  }

  const removeQueuedDoc = (id) => {
    setQueuedDocs((prev) => {
      const item = prev.find((d) => d.id === id)
      if (item?.previewUrl) URL.revokeObjectURL(item.previewUrl)
      return prev.filter((d) => d.id !== id)
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!form.disclaimerAccepted) {
      setError(t('auth:instRegister.validation.disclaimerRequired'))
      return
    }
    if (queuedDocs.length === 0) {
      setError(t('auth:instRegister.validation.docsRequired'))
      return
    }

    setSubmitting(true)
    try {
      const { raw } = await registerInstitution({
        institution_name: form.institutionName.trim(),
        institution_code: form.institutionCode.trim().toUpperCase(),
        registration_number: form.registrationNumber.trim(),
        institution_type: form.institutionType,
        affiliated_university: form.affiliatedUniversity.trim() || null,
        year_of_establishment: form.yearOfEstablishment ? Number(form.yearOfEstablishment) : null,
        official_email: form.officialEmail.trim() || form.repEmail.trim(),
        contact_number: form.contactNumber.trim() || form.repPhone.trim(),
        accreditation_details: form.accreditationDetails.trim() || null,
        address_line: form.addressLine.trim(),
        city: form.city.trim(),
        state: form.state.trim(),
        country: form.country.trim(),
        postal_code: form.postalCode.trim() || null,
        official_domain: form.officialDomain.trim(),
        website_url: form.websiteUrl.trim() || null,
        rep_full_name: form.repFullName.trim(),
        rep_designation: form.repDesignation.trim(),
        rep_email: form.repEmail.trim(),
        rep_phone: form.repPhone.trim(),
        password: form.password,
        accreditation_disclaimer_accepted: form.disclaimerAccepted,
      })

      const uploadedDocs = []
      for (const item of queuedDocs) {
        const fd = new FormData()
        fd.append('document_type', item.documentType)
        fd.append('file', item.file)
        const res = await api.post('/institutions/me/documents', fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        uploadedDocs.push(res.data)
      }

      setSubmittedSummary({
        institutionId: raw.institution_id,
        institutionName: form.institutionName.trim(),
        status: raw.institution_status || 'PENDING',
        documentsUploaded: uploadedDocs.length,
      })
    } catch (err) {
      setError(err.message || 'Institution registration failed. Please verify all inputs.')
    } finally {
      setSubmitting(false)
    }
  }

  if (submittedSummary) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-14 sm:px-6">
        <div className="rounded-3xl border border-emerald-200 bg-white p-8 text-center shadow-sm space-y-4">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-8 w-8" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900">{t('auth:instRegister.submitted.title')}</h1>
          <p className="text-sm text-slate-600">
            <strong>{submittedSummary.institutionName}</strong> •{' '}
            <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-mono text-xs font-bold text-amber-800">
              {submittedSummary.status}
            </span>{' '}
            ({submittedSummary.documentsUploaded})
          </p>
          <p className="text-xs text-slate-500">{t('auth:instRegister.submitted.body')}</p>
          <div className="pt-4">
            <Link
              to="/dashboard/institution"
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              {t('auth:instRegister.submitted.goToDashboard')}
              <ArrowRight className="h-4 w-4 rtl:rotate-180" />
            </Link>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl px-4 py-10 sm:px-6">
      <div className="mb-8">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700">
            <Building2 className="h-4 w-4" />
            {t('auth:instRegister.badge')}
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <ThemeSelector compact />
            <LanguageSelector compact />
          </div>
        </div>
        <h1 className="cc-page-title mt-3 font-bold text-slate-900 dark:text-slate-50">
          {t('auth:instRegister.title')}
        </h1>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{t('auth:instRegister.subtitle')}</p>

        {/* Progress Indicator */}
        <div className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {stepsList.map((s) => (
            <div
              key={s.id}
              className={`rounded-xl border px-3 py-2.5 text-xs transition ${
                step === s.id
                  ? 'border-indigo-500 bg-indigo-50 font-semibold text-indigo-800 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-200'
                  : step > s.id
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-950/45 dark:text-emerald-200'
                    : 'border-slate-200 bg-white text-slate-500 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-400'
              }`}
            >
              <span className="font-mono text-[11px]">0{s.id}</span>
              <p className="mt-0.5 truncate">{s.title}</p>
            </div>
          ))}
        </div>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8 space-y-6"
      >
        {error && (
          <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-700">
              1. {stepsList[0]?.title}
            </h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.institutionName')}
                </label>
                <input
                  type="text"
                  required
                  value={form.institutionName}
                  onChange={(e) => setForm((f) => ({ ...f, institutionName: e.target.value }))}
                  placeholder="Metropolitan Institute of Technology"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.institutionCode')}
                </label>
                <input
                  type="text"
                  required
                  maxLength={12}
                  value={form.institutionCode}
                  onChange={(e) => setForm((f) => ({ ...f, institutionCode: e.target.value.toUpperCase() }))}
                  placeholder="HIT2026"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.institutionType')}
                </label>
                <select
                  value={form.institutionType}
                  onChange={(e) => setForm((f) => ({ ...f, institutionType: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                >
                  <option value="University">{t('auth:instRegister.fields.types.University')}</option>
                  <option value="Engineering College">{t('auth:instRegister.fields.types.Engineering College')}</option>
                  <option value="Autonomous Institute">{t('auth:instRegister.fields.types.Autonomous Institute')}</option>
                  <option value="Polytechnic">{t('auth:instRegister.fields.types.Polytechnic')}</option>
                  <option value="Training Institute">{t('auth:instRegister.fields.types.Training Institute')}</option>
                  <option value="EdTech Academy">{t('auth:instRegister.fields.types.EdTech Academy')}</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.affiliatedUniversity')}
                </label>
                <input
                  type="text"
                  value={form.affiliatedUniversity}
                  onChange={(e) => setForm((f) => ({ ...f, affiliatedUniversity: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.yearOfEstablishment')}
                </label>
                <input
                  type="number"
                  min={1600}
                  max={2100}
                  value={form.yearOfEstablishment}
                  onChange={(e) => setForm((f) => ({ ...f, yearOfEstablishment: e.target.value }))}
                  placeholder="1998"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.registrationNumber')}
                </label>
                <input
                  type="text"
                  required
                  value={form.registrationNumber}
                  onChange={(e) => setForm((f) => ({ ...f, registrationNumber: e.target.value }))}
                  placeholder="EDU-REG-2026-0041"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.officialDomain')}
                </label>
                <input
                  type="text"
                  required
                  value={form.officialDomain}
                  onChange={(e) => setForm((f) => ({ ...f, officialDomain: e.target.value }))}
                  placeholder="hit.edu.in"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.websiteUrl')}
                </label>
                <input
                  type="url"
                  value={form.websiteUrl}
                  onChange={(e) => setForm((f) => ({ ...f, websiteUrl: e.target.value }))}
                  placeholder="https://hit.edu.in"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.officialEmail')}
                </label>
                <input
                  type="email"
                  value={form.officialEmail}
                  onChange={(e) => setForm((f) => ({ ...f, officialEmail: e.target.value }))}
                  placeholder="info@hit.edu.in"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.contactNumber')}
                </label>
                <input
                  type="tel"
                  value={form.contactNumber}
                  onChange={(e) => setForm((f) => ({ ...f, contactNumber: e.target.value }))}
                  placeholder="+91 80 2345 6789"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.accreditationDetails')}
                </label>
                <textarea
                  rows={2}
                  value={form.accreditationDetails}
                  onChange={(e) => setForm((f) => ({ ...f, accreditationDetails: e.target.value }))}
                  placeholder="NAAC / NBA / AICTE"
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2 text-sm"
                />
              </div>
            </div>
          </div>
        )}

        {step === 2 && (
          <div className="space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-700">
              2. {stepsList[1]?.title}
            </h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.addressLine')}
                </label>
                <input
                  type="text"
                  required
                  value={form.addressLine}
                  onChange={(e) => setForm((f) => ({ ...f, addressLine: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.city')}
                </label>
                <input
                  type="text"
                  required
                  value={form.city}
                  onChange={(e) => setForm((f) => ({ ...f, city: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.state')}
                </label>
                <input
                  type="text"
                  required
                  value={form.state}
                  onChange={(e) => setForm((f) => ({ ...f, state: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.country')}
                </label>
                <input
                  type="text"
                  required
                  value={form.country}
                  onChange={(e) => setForm((f) => ({ ...f, country: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.postalCode')}
                </label>
                <input
                  type="text"
                  value={form.postalCode}
                  onChange={(e) => setForm((f) => ({ ...f, postalCode: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-700">
              3. {stepsList[2]?.title}
            </h2>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.repFullName')}
                </label>
                <input
                  type="text"
                  required
                  value={form.repFullName}
                  onChange={(e) => setForm((f) => ({ ...f, repFullName: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.repDesignation')}
                </label>
                <input
                  type="text"
                  required
                  value={form.repDesignation}
                  onChange={(e) => setForm((f) => ({ ...f, repDesignation: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.repEmail')}
                </label>
                <input
                  type="email"
                  required
                  value={form.repEmail}
                  onChange={(e) => setForm((f) => ({ ...f, repEmail: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.repPhone')}
                </label>
                <input
                  type="tel"
                  required
                  value={form.repPhone}
                  onChange={(e) => setForm((f) => ({ ...f, repPhone: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.password')}
                </label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={form.password}
                  onChange={(e) => setForm((f) => ({ ...f, password: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.confirmPassword')}
                </label>
                <input
                  type="password"
                  required
                  value={form.confirmPassword}
                  onChange={(e) => setForm((f) => ({ ...f, confirmPassword: e.target.value }))}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>
          </div>
        )}

        {step === 4 && (
          <div className="space-y-5">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-700">
              4. {stepsList[3]?.title}
            </h2>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">
                  {t('auth:instRegister.fields.docType')}
                </label>
                <select
                  value={docType}
                  onChange={(e) => setDocType(e.target.value)}
                  className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm"
                >
                  {docTypeOptions.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100">
                  <Upload className="h-4 w-4" />
                  {t('auth:instRegister.fields.chooseFile')}
                  <input
                    type="file"
                    accept=".pdf,.jpg,.jpeg,.png"
                    multiple
                    className="hidden"
                    onChange={handleFileSelect}
                  />
                </label>
              </div>
            </div>

            {queuedDocs.length > 0 && (
              <div className="space-y-2">
                {queuedDocs.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs"
                  >
                    <div className="flex min-w-0 items-center gap-2.5">
                      <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-slate-900">{item.file.name}</p>
                        <p className="text-[11px] text-slate-500">
                          {t(`auth:instRegister.fields.docTypes.${item.documentType}`)} &bull;{' '}
                          {(item.file.size / 1024).toFixed(1)} KB
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <a
                        href={item.previewUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="font-semibold text-indigo-600 hover:underline"
                      >
                        {t('common:actions.preview')}
                      </a>
                      <button
                        type="button"
                        onClick={() => removeQueuedDoc(item.id)}
                        className="rounded-lg p-1 text-rose-600 hover:bg-rose-50"
                        aria-label={t('auth:instRegister.fields.removeDoc')}
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
              <label className="flex items-start gap-3 text-xs text-amber-950">
                <input
                  type="checkbox"
                  checked={form.disclaimerAccepted}
                  onChange={(e) => setForm((f) => ({ ...f, disclaimerAccepted: e.target.checked }))}
                  className="mt-0.5 h-4 w-4 rounded border-amber-400 text-indigo-600"
                />
                <span>
                  <strong className="inline-flex items-center gap-1 font-semibold">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    {t('auth:instRegister.fields.disclaimerTitle')}:
                  </strong>{' '}
                  {t('auth:instRegister.fields.disclaimerText')}
                </span>
              </label>
            </div>
          </div>
        )}

        <div className="flex items-center justify-between border-t border-slate-100 pt-5">
          {step > 1 ? (
            <button
              type="button"
              onClick={() => setStep((s) => s - 1)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-4 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-4 w-4 rtl:rotate-180" />
              {t('auth:instRegister.actions.previous')}
            </button>
          ) : (
            <span />
          )}

          {step < 4 ? (
            <button
              type="button"
              onClick={handleNext}
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              {t('auth:instRegister.actions.nextStep')}
              <ArrowRight className="h-4 w-4 rtl:rotate-180" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {submitting
                ? t('auth:instRegister.actions.submitting')
                : t('auth:instRegister.actions.submitApplication')}
            </button>
          )}
        </div>
      </form>
    </div>
  )
}
