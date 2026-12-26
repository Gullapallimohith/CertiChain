import { useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  FileText,
  GraduationCap,
  Mail,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
  UserCheck,
  Briefcase,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../services/api'
import { useAuth } from '../context/AuthContext'
import { GoogleMark, MicrosoftMark } from '../components/common/SocialAuthButtons'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'
import { normalizeLanguageCode } from '../i18n/languages'
import { DEFAULT_THEME_MODE, THEME_STORAGE_KEY, normalizeThemeMode } from '../context/ThemeContext'

const MAX_BYTES = 10 * 1024 * 1024
const ALLOWED_EXTS = ['.pdf', '.jpg', '.jpeg', '.png']

export default function OAuthOnboardingPage() {
  const { t, i18n } = useTranslation(['auth', 'common'])
  const location = useLocation()
  const navigate = useNavigate()
  const { applySessionTokens } = useAuth()

  const onboardingProfile = location.state?.onboardingProfile || null
  const onboardingTicket = location.state?.onboardingTicket || ''

  const [fullName, setFullName] = useState(onboardingProfile?.full_name || '')
  const [selectedRole, setSelectedRole] = useState('STUDENT')
  const [termsAccepted, setTermsAccepted] = useState(false)
  const [privacyAccepted, setPrivacyAccepted] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [avatarFailed, setAvatarFailed] = useState(false)

  // Institution multi-step state (when selectedRole === 'INSTITUTION')
  const [instStep, setInstStep] = useState(1)
  const [docType, setDocType] = useState('REGISTRATION_CERTIFICATE')
  const [queuedDocs, setQueuedDocs] = useState([])
  const [instSubmitted, setInstSubmitted] = useState(null)
  const [instForm, setInstForm] = useState({
    institutionName: '',
    institutionCode: '',
    institutionType: 'University',
    affiliatedUniversity: '',
    yearOfEstablishment: '',
    websiteUrl: '',
    officialDomain: '',
    officialEmail: onboardingProfile?.email || '',
    contactNumber: '',
    registrationNumber: '',
    accreditationDetails: '',
    addressLine: '',
    city: '',
    state: '',
    country: 'India',
    postalCode: '',
    repDesignation: 'Registrar',
    repPhone: '',
    disclaimerAccepted: false,
  })

  if (!onboardingProfile || !onboardingTicket) {
    return (
      <div className="mx-auto max-w-lg px-4 py-14 sm:px-6">
        <div className="rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-slate-700 dark:bg-[#162033] space-y-4">
          <ShieldAlert className="mx-auto h-10 w-10 text-amber-600 dark:text-amber-400" />
          <h1 className="cc-page-title font-bold text-slate-900 dark:text-slate-100">
            {t('auth:oauth.onboarding.sessionMissingTitle')}
          </h1>
          <p className="text-xs text-slate-600 dark:text-slate-300">
            {t('auth:oauth.onboarding.sessionMissingBody')}
          </p>
          <Link
            to="/login"
            className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
          >
            <ArrowLeft className="h-3.5 w-3.5 rtl:rotate-180" />
            {t('auth:oauth.backToLogin')}
          </Link>
        </div>
      </div>
    )
  }

  if (instSubmitted) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-14 sm:px-6">
        <div className="rounded-3xl border border-emerald-200 bg-white p-8 text-center shadow-sm dark:border-emerald-500/40 dark:bg-[#162033] space-y-4">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 dark:bg-emerald-950/60 dark:text-emerald-400">
            <CheckCircle2 className="h-8 w-8" />
          </div>
          <h1 className="cc-page-title font-bold text-slate-900 dark:text-slate-100">
            {t('auth:instRegister.submitted.title')}
          </h1>
          <p className="text-sm text-slate-600 dark:text-slate-300">
            <strong>{instSubmitted.institutionName}</strong> &bull;{' '}
            <span className="rounded-full bg-amber-50 px-2.5 py-0.5 font-mono text-xs font-bold text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
              {instSubmitted.status}
            </span>{' '}
            ({instSubmitted.documentsUploaded})
          </p>
          <p className="text-xs text-slate-500 dark:text-slate-400">{t('auth:instRegister.submitted.body')}</p>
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

  const isEmailOtp = onboardingProfile.provider === 'email_otp'
  const ProviderIcon = isEmailOtp ? Mail : onboardingProfile.provider === 'microsoft' ? MicrosoftMark : GoogleMark
  const providerLabel = isEmailOtp
    ? t('auth:emailOtp.providerLabel')
    : onboardingProfile.provider === 'microsoft'
      ? 'Microsoft'
      : 'Google'
  const onboardingCompleteEndpoint = isEmailOtp ? '/auth/email-otp/onboarding/complete' : '/auth/oauth/onboarding/complete'
  const onboardingInstitutionEndpoint = isEmailOtp
    ? '/auth/email-otp/onboarding/institution'
    : '/auth/oauth/onboarding/institution'
  const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const activeTheme = normalizeThemeMode(
    typeof window !== 'undefined' ? window.localStorage.getItem(THEME_STORAGE_KEY) : null,
    DEFAULT_THEME_MODE,
  )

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

  const handleStandardSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!fullName.trim() || fullName.trim().length < 2) {
      setError(t('auth:errors.required'))
      return
    }
    if (!termsAccepted || !privacyAccepted) {
      setError(t('auth:oauth.onboarding.policiesRequired'))
      return
    }

    setSubmitting(true)
    try {
      const { data } = await api.post(onboardingCompleteEndpoint, {
        ticket: onboardingTicket,
        full_name: fullName.trim(),
        role: selectedRole,
        terms_accepted: termsAccepted,
        privacy_accepted: privacyAccepted,
        preferred_language: activeLang,
        preferred_theme: activeTheme,
      })
      const user = await applySessionTokens(data)
      navigate(user?.role === 'EMPLOYER' ? '/dashboard/employer' : '/dashboard/student', { replace: true })
    } catch (err) {
      setError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setSubmitting(false)
    }
  }

  const validateInstStep = (stepNum) => {
    setError('')
    if (stepNum === 1) {
      if (
        !instForm.institutionName.trim() ||
        !instForm.institutionCode.trim() ||
        !instForm.registrationNumber.trim() ||
        !instForm.officialDomain.trim()
      ) {
        setError(t('auth:instRegister.validation.step1Required'))
        return false
      }
    }
    if (stepNum === 2) {
      if (!instForm.addressLine.trim() || !instForm.city.trim() || !instForm.state.trim() || !instForm.country.trim()) {
        setError(t('auth:instRegister.validation.step2Required'))
        return false
      }
    }
    if (stepNum === 3) {
      if (!fullName.trim() || !instForm.repDesignation.trim() || !instForm.repPhone.trim()) {
        setError(t('auth:instRegister.validation.step3Required'))
        return false
      }
    }
    return true
  }

  const handleInstFileSelect = (e) => {
    setError('')
    const files = Array.from(e.target.files || [])
    for (const file of files) {
      const lower = file.name.toLowerCase()
      if (!ALLOWED_EXTS.some((ext) => lower.endsWith(ext))) {
        setError(t('auth:instRegister.validation.unsupportedFile'))
        return
      }
      if (file.size === 0 || file.size > MAX_BYTES) {
        setError(t('auth:instRegister.validation.fileTooLarge'))
        return
      }
      setQueuedDocs((prev) => [
        ...prev,
        { id: `${Date.now()}-${Math.random()}`, file, documentType: docType, previewUrl: URL.createObjectURL(file) },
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

  const handleInstitutionSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!termsAccepted || !privacyAccepted) {
      setError(t('auth:oauth.onboarding.policiesRequired'))
      return
    }
    if (!instForm.disclaimerAccepted) {
      setError(t('auth:instRegister.validation.disclaimerRequired'))
      return
    }
    if (queuedDocs.length === 0) {
      setError(t('auth:instRegister.validation.docsRequired'))
      return
    }

    setSubmitting(true)
    try {
      const { data } = await api.post(onboardingInstitutionEndpoint, {
        ticket: onboardingTicket,
        institution_name: instForm.institutionName.trim(),
        institution_code: instForm.institutionCode.trim().toUpperCase(),
        registration_number: instForm.registrationNumber.trim(),
        institution_type: instForm.institutionType,
        affiliated_university: instForm.affiliatedUniversity.trim() || null,
        year_of_establishment: instForm.yearOfEstablishment ? Number(instForm.yearOfEstablishment) : null,
        official_email: instForm.officialEmail.trim() || onboardingProfile.email,
        contact_number: instForm.contactNumber.trim() || instForm.repPhone.trim(),
        accreditation_details: instForm.accreditationDetails.trim() || null,
        address_line: instForm.addressLine.trim(),
        city: instForm.city.trim(),
        state: instForm.state.trim(),
        country: instForm.country.trim(),
        postal_code: instForm.postalCode.trim() || null,
        official_domain: instForm.officialDomain.trim(),
        website_url: instForm.websiteUrl.trim() || null,
        rep_full_name: fullName.trim(),
        rep_designation: instForm.repDesignation.trim(),
        rep_phone: instForm.repPhone.trim(),
        accreditation_disclaimer_accepted: instForm.disclaimerAccepted,
        terms_accepted: termsAccepted,
        privacy_accepted: privacyAccepted,
        preferred_language: activeLang,
        preferred_theme: activeTheme,
      })

      await applySessionTokens(data)

      let uploadedCount = 0
      for (const item of queuedDocs) {
        const fd = new FormData()
        fd.append('document_type', item.documentType)
        fd.append('file', item.file)
        await api.post('/institutions/me/documents', fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        })
        uploadedCount += 1
      }

      setInstSubmitted({
        institutionName: instForm.institutionName.trim(),
        status: data.institution_status || 'PENDING',
        documentsUploaded: uploadedCount,
      })
    } catch (err) {
      setError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-700 dark:bg-[#162033] sm:p-8 space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-2">
            <div className="inline-flex items-center gap-2 rounded-full bg-indigo-50 px-3 py-1 text-xs font-semibold text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
              <ProviderIcon className="h-3.5 w-3.5" />
              <span>{t('auth:oauth.onboarding.badge', { provider: providerLabel })}</span>
            </div>
            <h1 className="cc-page-title font-bold text-slate-900 dark:text-slate-100">
              {t('auth:oauth.onboarding.title')}
            </h1>
            <p className="text-xs text-slate-600 dark:text-slate-300">{t('auth:oauth.onboarding.subtitle')}</p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <ThemeSelector compact />
            <LanguageSelector compact />
          </div>
        </div>

        {/* Verified Provider Profile Card */}
        <div
          className="flex flex-wrap items-center gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-4 dark:border-slate-700 dark:bg-slate-800/70"
          data-testid="oauth-onboarding-profile"
        >
          {onboardingProfile.profile_picture_url && !avatarFailed ? (
            <img
              src={onboardingProfile.profile_picture_url}
              alt={onboardingProfile.full_name}
              onError={() => setAvatarFailed(true)}
              className="h-12 w-12 rounded-full border border-slate-200 object-cover dark:border-slate-600"
            />
          ) : (
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-600 text-sm font-bold text-white">
              {(fullName || onboardingProfile.email || 'U').slice(0, 2).toUpperCase()}
            </div>
          )}
          <div className="min-w-0 flex-1 space-y-0.5">
            <div className="flex flex-wrap items-center gap-2">
              <p className="truncate text-sm font-bold text-slate-900 dark:text-slate-100" data-ltr="true">
                {onboardingProfile.email}
              </p>
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                <UserCheck className="h-3 w-3" />
                {t('auth:oauth.onboarding.verifiedEmailBadge', { provider: providerLabel })}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">
              {t('auth:oauth.onboarding.accountNotCreatedYet')}
            </p>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="cc-error-text flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-800 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        {/* Role Selector */}
        <div className="space-y-2">
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
            {t('auth:oauth.onboarding.selectRoleLabel')}
          </label>
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              {
                value: 'STUDENT',
                Icon: GraduationCap,
                title: t('auth:register.studentRoleTitle'),
                desc: t('auth:register.studentRoleDesc'),
              },
              {
                value: 'EMPLOYER',
                Icon: Briefcase,
                title: t('auth:register.employerRoleTitle'),
                desc: t('auth:register.employerRoleDesc'),
              },
              {
                value: 'INSTITUTION',
                Icon: Building2,
                title: t('auth:oauth.onboarding.institutionRoleTitle'),
                desc: t('auth:oauth.onboarding.institutionRoleDesc'),
              },
            ].map((opt) => {
              const Icon = opt.Icon
              const active = selectedRole === opt.value
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => {
                    setError('')
                    setSelectedRole(opt.value)
                  }}
                  data-testid={`oauth-role-${opt.value.toLowerCase()}`}
                  className={`rounded-2xl border p-4 text-start transition ${
                    active
                      ? 'border-indigo-500 bg-indigo-50/80 ring-1 ring-indigo-500 dark:border-indigo-400 dark:bg-indigo-950/60 dark:ring-indigo-400'
                      : 'border-slate-200 hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800/70'
                  }`}
                >
                  <Icon className="h-5 w-5 text-indigo-600 dark:text-indigo-400" />
                  <p className="mt-2 text-sm font-bold text-slate-900 dark:text-slate-100">{opt.title}</p>
                  <p className="mt-1 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">{opt.desc}</p>
                </button>
              )
            })}
          </div>
          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            <ShieldCheck className="me-1 inline h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
            {t('auth:oauth.onboarding.governanceNote')}
          </p>
        </div>

        {/* Full Name */}
        <div>
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
            {t('auth:register.fullNameLabel')}
          </label>
          <input
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500 dark:border-slate-600 dark:bg-slate-800"
          />
        </div>

        {selectedRole !== 'INSTITUTION' ? (
          <form onSubmit={handleStandardSubmit} className="space-y-5">
            <div className="space-y-2.5 rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs dark:border-slate-700 dark:bg-slate-800/70">
              <label className="flex items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={termsAccepted}
                  onChange={(e) => setTermsAccepted(e.target.checked)}
                  data-testid="oauth-accept-terms"
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span className="text-slate-700 dark:text-slate-200">
                  {t('auth:oauth.onboarding.acceptTermsPrefix')}{' '}
                  <Link to="/terms" target="_blank" className="font-semibold text-indigo-600 underline dark:text-indigo-400">
                    {t('common:footer.termsOfUse')}
                  </Link>
                </span>
              </label>
              <label className="flex items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={privacyAccepted}
                  onChange={(e) => setPrivacyAccepted(e.target.checked)}
                  data-testid="oauth-accept-privacy"
                  className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                />
                <span className="text-slate-700 dark:text-slate-200">
                  {t('auth:oauth.onboarding.acceptPrivacyPrefix')}{' '}
                  <Link to="/privacy" target="_blank" className="font-semibold text-indigo-600 underline dark:text-indigo-400">
                    {t('common:footer.privacyPolicy')}
                  </Link>
                </span>
              </label>
            </div>

            <button
              type="submit"
              disabled={submitting}
              data-testid="oauth-complete-onboarding-btn"
              className="w-full rounded-xl bg-indigo-600 py-3 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {submitting ? t('auth:oauth.onboarding.completingBtn') : t('auth:oauth.onboarding.completeBtn')}
            </button>
          </form>
        ) : (
          <form onSubmit={handleInstitutionSubmit} className="space-y-5 border-t border-slate-200 pt-5 dark:border-slate-700">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {(t('auth:instRegister.steps', { returnObjects: true }) || []).map((s) => (
                <div
                  key={s.id}
                  className={`rounded-xl border px-3 py-2 text-xs ${
                    instStep === s.id
                      ? 'border-indigo-500 bg-indigo-50 font-semibold text-indigo-800 dark:border-indigo-400 dark:bg-indigo-950/60 dark:text-indigo-200'
                      : instStep > s.id
                        ? 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-950/40 dark:text-emerald-200'
                        : 'border-slate-200 text-slate-500 dark:border-slate-700 dark:text-slate-400'
                  }`}
                >
                  <span className="font-mono text-[10px]">0{s.id}</span>
                  <p className="truncate">{s.title}</p>
                </div>
              ))}
            </div>

            {instStep === 1 && (
              <div className="grid gap-3.5 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.institutionName')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.institutionName}
                    onChange={(e) => setInstForm((f) => ({ ...f, institutionName: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.institutionCode')}
                  </label>
                  <input
                    type="text"
                    required
                    maxLength={12}
                    value={instForm.institutionCode}
                    onChange={(e) => setInstForm((f) => ({ ...f, institutionCode: e.target.value.toUpperCase() }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.institutionType')}
                  </label>
                  <select
                    value={instForm.institutionType}
                    onChange={(e) => setInstForm((f) => ({ ...f, institutionType: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  >
                    {['University', 'Engineering College', 'Autonomous Institute', 'Polytechnic', 'Training Institute', 'EdTech Academy'].map((val) => (
                      <option key={val} value={val}>
                        {t(`auth:instRegister.fields.types.${val}`)}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.registrationNumber')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.registrationNumber}
                    onChange={(e) => setInstForm((f) => ({ ...f, registrationNumber: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.officialDomain')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.officialDomain}
                    onChange={(e) => setInstForm((f) => ({ ...f, officialDomain: e.target.value }))}
                    placeholder="institute.edu"
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
              </div>
            )}

            {instStep === 2 && (
              <div className="grid gap-3.5 sm:grid-cols-2">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.addressLine')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.addressLine}
                    onChange={(e) => setInstForm((f) => ({ ...f, addressLine: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.city')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.city}
                    onChange={(e) => setInstForm((f) => ({ ...f, city: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.state')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.state}
                    onChange={(e) => setInstForm((f) => ({ ...f, state: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.country')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.country}
                    onChange={(e) => setInstForm((f) => ({ ...f, country: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.postalCode')}
                  </label>
                  <input
                    type="text"
                    value={instForm.postalCode}
                    onChange={(e) => setInstForm((f) => ({ ...f, postalCode: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
              </div>
            )}

            {instStep === 3 && (
              <div className="grid gap-3.5 sm:grid-cols-2">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.repDesignation')}
                  </label>
                  <input
                    type="text"
                    required
                    value={instForm.repDesignation}
                    onChange={(e) => setInstForm((f) => ({ ...f, repDesignation: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    {t('auth:instRegister.fields.repPhone')}
                  </label>
                  <input
                    type="tel"
                    required
                    value={instForm.repPhone}
                    onChange={(e) => setInstForm((f) => ({ ...f, repPhone: e.target.value }))}
                    className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                  />
                </div>
              </div>
            )}

            {instStep === 4 && (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-2">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                      {t('auth:instRegister.fields.docType')}
                    </label>
                    <select
                      value={docType}
                      onChange={(e) => setDocType(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm dark:border-slate-600 dark:bg-slate-800"
                    >
                      {docTypeOptions.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="flex items-end">
                    <label className="flex w-full cursor-pointer items-center justify-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-2.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-100 dark:border-indigo-500/40 dark:bg-indigo-950/60 dark:text-indigo-200">
                      <Upload className="h-4 w-4" />
                      {t('auth:instRegister.fields.chooseFile')}
                      <input type="file" accept=".pdf,.jpg,.jpeg,.png" multiple className="hidden" onChange={handleInstFileSelect} />
                    </label>
                  </div>
                </div>

                {queuedDocs.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-2.5 text-xs dark:border-slate-700 dark:bg-slate-800"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <FileText className="h-4 w-4 shrink-0 text-indigo-600" />
                      <span className="truncate font-semibold">{item.file.name}</span>
                    </div>
                    <button type="button" onClick={() => removeQueuedDoc(item.id)} className="text-rose-600">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                ))}

                <div className="space-y-2 rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs dark:border-slate-700 dark:bg-slate-800/70">
                  <label className="flex items-start gap-2.5">
                    <input
                      type="checkbox"
                      checked={termsAccepted}
                      onChange={(e) => setTermsAccepted(e.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                    <span>
                      {t('auth:oauth.onboarding.acceptTermsPrefix')}{' '}
                      <Link to="/terms" target="_blank" className="font-semibold text-indigo-600 underline">
                        {t('common:footer.termsOfUse')}
                      </Link>
                    </span>
                  </label>
                  <label className="flex items-start gap-2.5">
                    <input
                      type="checkbox"
                      checked={privacyAccepted}
                      onChange={(e) => setPrivacyAccepted(e.target.checked)}
                      className="mt-0.5 h-4 w-4 rounded border-slate-300 text-indigo-600"
                    />
                    <span>
                      {t('auth:oauth.onboarding.acceptPrivacyPrefix')}{' '}
                      <Link to="/privacy" target="_blank" className="font-semibold text-indigo-600 underline">
                        {t('common:footer.privacyPolicy')}
                      </Link>
                    </span>
                  </label>
                </div>

                <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 dark:border-amber-500/40 dark:bg-amber-950/50">
                  <label className="flex items-start gap-3 text-xs text-amber-950 dark:text-amber-200">
                    <input
                      type="checkbox"
                      checked={instForm.disclaimerAccepted}
                      onChange={(e) => setInstForm((f) => ({ ...f, disclaimerAccepted: e.target.checked }))}
                      className="mt-0.5 h-4 w-4 rounded border-amber-400 text-indigo-600"
                    />
                    <span>
                      <strong className="font-semibold">{t('auth:instRegister.fields.disclaimerTitle')}:</strong>{' '}
                      {t('auth:instRegister.fields.disclaimerText')}
                    </span>
                  </label>
                </div>
              </div>
            )}

            <div className="flex items-center justify-between pt-2">
              {instStep > 1 ? (
                <button
                  type="button"
                  onClick={() => setInstStep((s) => s - 1)}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-4 py-2 text-xs font-semibold dark:border-slate-700"
                >
                  <ArrowLeft className="h-4 w-4 rtl:rotate-180" />
                  {t('auth:instRegister.actions.previous')}
                </button>
              ) : (
                <span />
              )}

              {instStep < 4 ? (
                <button
                  type="button"
                  onClick={() => validateInstStep(instStep) && setInstStep((s) => s + 1)}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-5 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  {t('auth:instRegister.actions.nextStep')}
                  <ArrowRight className="h-4 w-4 rtl:rotate-180" />
                </button>
              ) : (
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
                >
                  {submitting
                    ? t('auth:instRegister.actions.submitting')
                    : t('auth:instRegister.actions.submitApplication')}
                </button>
              )}
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
