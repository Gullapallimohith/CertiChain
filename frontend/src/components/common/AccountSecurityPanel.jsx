import { useCallback, useEffect, useState } from 'react'
import { ShieldCheck, KeyRound, Lock, Copy, Check, AlertTriangle, LogOut, RefreshCw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import ConfirmModal from './ConfirmModal'
import ConnectedAccountsCard from './ConnectedAccountsCard'
import LanguagePreferencesCard from './LanguagePreferencesCard'

export default function AccountSecurityPanel({ onSessionInvalidated }) {
  const { t } = useTranslation('dashboards')
  const { user, applySessionTokens } = useAuth()
  const hasPassword = user?.hasPassword !== false
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')

  // Enrollment flow
  const [enrollData, setEnrollData] = useState(null)
  const [enrollPassword, setEnrollPassword] = useState('')
  const [enrollOtp, setEnrollOtp] = useState('')
  const [recoveryCodes, setRecoveryCodes] = useState(null)
  const [copiedCodes, setCopiedCodes] = useState(false)

  // Disable / Regenerate
  const [disablePw, setDisablePw] = useState('')
  const [disableOtp, setDisableOtp] = useState('')
  const [showDisableConfirm, setShowDisableConfirm] = useState(false)

  // Change password
  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', totp_code: '' })
  const [savingPw, setSavingPw] = useState(false)

  const loadStatus = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get('/auth/mfa/status')
      setStatus(data)
    } catch (err) {
      if (err?.canceled) return
      setError(err.message || 'Failed to load MFA security status.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadStatus()
  }, [loadStatus])

  const handleStartEnroll = async () => {
    setError('')
    setToast('')
    setRecoveryCodes(null)
    try {
      const { data } = await api.post('/auth/mfa/enroll')
      setEnrollData(data)
    } catch (err) {
      setError(err.message || 'Could not initiate TOTP enrollment.')
    }
  }

  const handleVerifyEnroll = async (e) => {
    e.preventDefault()
    setError('')
    try {
      const { data } = await api.post('/auth/mfa/verify-enrollment', {
        current_password: hasPassword ? enrollPassword : null,
        totp_code: enrollOtp.trim(),
      })
      setRecoveryCodes(data.recovery_codes || [])
      setEnrollData(null)
      setEnrollPassword('')
      setEnrollOtp('')
      setToast(data.message || 'Two-factor authentication is now active.')
      await loadStatus()
    } catch (err) {
      setError(err.message || 'Invalid verification code or password.')
    }
  }

  const handleDisableMfa = async () => {
    setError('')
    try {
      const { data } = await api.post('/auth/mfa/disable', {
        current_password: hasPassword ? disablePw : null,
        totp_code: disableOtp.trim() || null,
      })
      if (data?.access_token) {
        localStorage.setItem('certichain_access_token', data.access_token)
      }
      setShowDisableConfirm(false)
      setDisablePw('')
      setDisableOtp('')
      setRecoveryCodes(null)
      setToast('Two-factor authentication disabled. Other sessions were invalidated.')
      await loadStatus()
    } catch (err) {
      setShowDisableConfirm(false)
      setError(err.message || 'Could not disable two-factor authentication.')
    }
  }

  const handleChangePassword = async (e) => {
    e.preventDefault()
    setError('')
    setToast('')
    setSavingPw(true)
    try {
      const { data } = await api.post('/auth/change-password', {
        current_password: pwForm.current_password,
        new_password: pwForm.new_password,
        totp_code: pwForm.totp_code.trim() || null,
      })
      if (data?.access_token) {
        await applySessionTokens({ ...data, user: undefined })
        localStorage.setItem('certichain_access_token', data.access_token)
      }
      setPwForm({ current_password: '', new_password: '', totp_code: '' })
      setToast('Password changed successfully.')
    } catch (err) {
      setError(err.message || 'Password change failed.')
    } finally {
      setSavingPw(false)
    }
  }

  const handleLogoutAll = async () => {
    try {
      await api.post('/auth/logout-all')
      setToast('All active sessions invalidated.')
      onSessionInvalidated?.()
    } catch (err) {
      setError(err.message || 'Could not revoke sessions.')
    }
  }

  const copyRecoveryCodes = async () => {
    if (!recoveryCodes?.length) return
    await navigator.clipboard.writeText(recoveryCodes.join('\n'))
    setCopiedCodes(true)
    setTimeout(() => setCopiedCodes(false), 2000)
  }

  return (
    <div className="space-y-6">
      <LanguagePreferencesCard />
      <ConnectedAccountsCard onDataChanged={loadStatus} />
      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          {error}
        </div>
      )}
      {toast && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
          {toast}
        </div>
      )}

      {recoveryCodes && recoveryCodes.length > 0 && (
        <div className="rounded-2xl border border-amber-300 bg-amber-50 p-5 space-y-3">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-2 text-amber-950">
              <AlertTriangle className="h-5 w-5 text-amber-700" />
              <h3 className="text-sm font-bold">{t('panels.securityRecoveryHeading')}</h3>
            </div>
            <button
              type="button"
              onClick={copyRecoveryCodes}
              className="inline-flex items-center gap-1 rounded-lg bg-amber-900 px-3 py-1.5 text-xs font-semibold text-white"
            >
              {copiedCodes ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedCodes ? t('common:actions.copied') : t('common:actions.copy')}
            </button>
          </div>
          <p className="text-xs text-amber-900">
            For security, these 8 one-time recovery codes are shown once and never retrievable again after you leave
            this view.
          </p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {recoveryCodes.map((c) => (
              <code
                key={c}
                className="rounded-lg border border-amber-200 bg-white px-2.5 py-1.5 text-center font-mono text-xs font-bold text-slate-900"
              >
                {c}
              </code>
            ))}
          </div>
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-slate-900">{t('security.title')}</h2>
              <p className="text-xs text-slate-500">
                {t('security.subtitle')}
              </p>
            </div>
          </div>
          {status && (
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${
                status.totp_enabled
                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                  : 'bg-slate-100 text-slate-700 border border-slate-200'
              }`}
            >
              {status.totp_enabled
                ? `${t('security.mfaEnabled')} (${t('security.recoveryRemaining', { count: status.recovery_codes_remaining })})`
                : t('security.mfaDisabled')}
            </span>
          )}
        </div>

        {loading ? (
          <p className="text-xs text-slate-500">Checking MFA status...</p>
        ) : !status?.totp_enabled ? (
          <div className="space-y-4">
            {!enrollData ? (
              <button
                type="button"
                onClick={handleStartEnroll}
                className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white hover:bg-indigo-700"
              >
                <KeyRound className="h-4 w-4" />
                {t('security.setupBtn')}
              </button>
            ) : (
              <form onSubmit={handleVerifyEnroll} className="grid gap-6 rounded-xl border border-indigo-100 bg-indigo-50/40 p-5 md:grid-cols-12">
                <div className="md:col-span-5 flex flex-col items-center justify-center rounded-xl border border-slate-200 bg-white p-4">
                  <img
                    src={enrollData.qr_code_data_url}
                    alt="Authenticator QR Code"
                    className="h-44 w-44 rounded-lg"
                  />
                  <p className="mt-2 text-[11px] font-medium text-slate-500">Manual Secret:</p>
                  <code className="mt-0.5 break-all rounded bg-slate-100 px-2 py-1 font-mono text-[11px] text-slate-800">
                    {enrollData.manual_entry_secret}
                  </code>
                </div>
                <div className="md:col-span-7 space-y-3">
                  <h3 className="text-sm font-bold text-slate-900">{t('panels.securityEnrollHeading')}</h3>
                  <p className="text-xs text-slate-600">
                    Scan the QR code in Google Authenticator, Authy, or 1Password, then confirm your password and the
                    6-digit code.
                  </p>
                  {hasPassword && (
                    <div>
                      <label className="block text-xs font-semibold text-slate-700">Current Account Password *</label>
                      <input
                        type="password"
                        required
                        value={enrollPassword}
                        onChange={(e) => setEnrollPassword(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
                      />
                    </div>
                  )}
                  <div>
                    <label className="block text-xs font-semibold text-slate-700">6-Digit Authenticator OTP *</label>
                    <input
                      type="text"
                      required
                      maxLength={8}
                      value={enrollOtp}
                      onChange={(e) => setEnrollOtp(e.target.value)}
                      placeholder="123456"
                      className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-xs"
                    />
                  </div>
                  <div className="flex gap-2">
                    <button
                      type="submit"
                      className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                    >
                      {t('security.verifyEnrollBtn')}
                    </button>
                    <button
                      type="button"
                      onClick={() => setEnrollData(null)}
                      className="rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              </form>
            )}
          </div>
        ) : (
          <div className="grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-3">
            {hasPassword && (
              <input
                type="password"
                value={disablePw}
                onChange={(e) => setDisablePw(e.target.value)}
                placeholder="Current password"
                className="rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs"
              />
            )}
            <input
              type="text"
              value={disableOtp}
              onChange={(e) => setDisableOtp(e.target.value)}
              placeholder="6-digit OTP"
              className="rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-xs"
            />
            <button
              type="button"
              disabled={(hasPassword && !disablePw) || !disableOtp}
              onClick={() => setShowDisableConfirm(true)}
              className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
            >
              {t('security.disableBtn')}
            </button>
          </div>
        )}
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {hasPassword ? (
          <form onSubmit={handleChangePassword} className="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs space-y-4">
            <div className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-indigo-600" />
              <h3 className="text-sm font-bold text-slate-900">{t('security.changePasswordTitle')}</h3>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-700">{t('security.currentPassword')} *</label>
                <input
                  type="password"
                  required
                  value={pwForm.current_password}
                  onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700">{t('security.newPassword')} *</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={pwForm.new_password}
                  onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-xs"
                />
              </div>
            </div>
            {status?.totp_enabled && (
              <div className="max-w-xs">
                <label className="block text-xs font-semibold text-slate-700">{t('security.totpCode')} *</label>
                <input
                  type="text"
                  required
                  value={pwForm.totp_code}
                  onChange={(e) => setPwForm({ ...pwForm, totp_code: e.target.value })}
                  placeholder="123456"
                  className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-mono text-xs"
                />
              </div>
            )}
            <button
              type="submit"
              disabled={savingPw}
              className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {savingPw ? t('shell.languagePrefs.savingBtn') : t('security.updatePasswordBtn')}
            </button>
          </form>
        ) : (
          <div className="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs flex items-center gap-3 text-xs text-slate-600">
            <Lock className="h-5 w-5 shrink-0 text-indigo-600" />
            <span>{t('connectedAccounts.passwordlessPanelNotice')}</span>
          </div>
        )}

        <div className="lg:col-span-4 rounded-2xl border border-slate-200 bg-white p-6 shadow-xs flex flex-col justify-between space-y-4">
          <div>
            <h3 className="text-sm font-bold text-slate-900">{t('panels.securitySessionControls')}</h3>
            <p className="mt-1 text-xs leading-relaxed text-slate-600">
              Invalidate every issued JWT and refresh token across all browsers immediately.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={loadStatus}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 px-3 py-2 text-xs font-semibold text-slate-700"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              {t('panels.securityRefreshStatus')}
            </button>
            <button
              type="button"
              onClick={handleLogoutAll}
              className="inline-flex items-center gap-1.5 rounded-xl border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100"
            >
              <LogOut className="h-3.5 w-3.5" />
              {t('panels.securitySignOutAll')}
            </button>
          </div>
        </div>
      </div>

      <ConfirmModal
        open={showDisableConfirm}
        title="Disable Two-Factor Authentication?"
        description="Disabling TOTP MFA reduces account security and invalidates your unused backup recovery codes."
        variant="danger"
        onClose={() => setShowDisableConfirm(false)}
        onConfirm={handleDisableMfa}
      />
    </div>
  )
}
