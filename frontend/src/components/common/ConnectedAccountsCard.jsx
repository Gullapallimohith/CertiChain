import { useCallback, useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Link2,
  Loader2,
  Lock,
  Mail,
  ShieldCheck,
  Unlink,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import api from '../../services/api'
import { useAuth } from '../../context/AuthContext'
import { GoogleMark, MicrosoftMark } from './SocialAuthButtons'
import ConfirmModal from './ConfirmModal'
import { formatLocalizedDateTime } from '../../utils/formatIntl'
import { normalizeLanguageCode } from '../../i18n/languages'

export default function ConnectedAccountsCard({ onDataChanged }) {
  const { t, i18n } = useTranslation(['dashboards', 'auth', 'common'])
  const activeLang = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const { user, applySessionTokens, refreshSession } = useAuth()
  const location = useLocation()

  const [connData, setConnData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [toast, setToast] = useState('')
  const [busyProvider, setBusyProvider] = useState('')

  // Step-up reauthentication form (for password-enabled users whose recent auth window expired)
  const [reauthPassword, setReauthPassword] = useState('')
  const [reauthTotp, setReauthTotp] = useState('')
  const [reauthenticating, setReauthenticating] = useState(false)

  // Set initial local password (for OAuth-created passwordless users)
  const [newLocalPassword, setNewLocalPassword] = useState('')
  const [confirmLocalPassword, setConfirmLocalPassword] = useState('')
  const [localPwTotp, setLocalPwTotp] = useState('')
  const [settingLocalPw, setSettingLocalPw] = useState(false)

  // Passwordless Email OTP step-up reauthentication state
  const [emailReauthSent, setEmailReauthSent] = useState(false)
  const [emailReauthOtp, setEmailReauthOtp] = useState('')
  const [emailReauthTotp, setEmailReauthTotp] = useState('')
  const [requestingEmailReauth, setRequestingEmailReauth] = useState(false)
  const [verifyingEmailReauth, setVerifyingEmailReauth] = useState(false)

  // Unlink confirmation modal
  const [unlinkTarget, setUnlinkTarget] = useState(null)

  const loadConnections = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get('/auth/oauth/connections')
      setConnData(data)
    } catch (err) {
      if (err?.canceled) return
      setError(err?.message || t('dashboards:connectedAccounts.loadFailed'))
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    loadConnections()
  }, [loadConnections])

  const handleReauthenticatePassword = async (e) => {
    e.preventDefault()
    setError('')
    setToast('')
    setReauthenticating(true)
    try {
      const { data } = await api.post('/auth/reauthenticate', {
        password: reauthPassword,
        totp_code: reauthTotp.trim() || null,
      })
      await applySessionTokens(data)
      setReauthPassword('')
      setReauthTotp('')
      setToast(t('dashboards:connectedAccounts.reauthSuccess'))
      await loadConnections()
    } catch (err) {
      setError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setReauthenticating(false)
    }
  }

  const handleReauthenticateOAuth = async (providerKey) => {
    setError('')
    setBusyProvider(providerKey)
    try {
      const { data } = await api.post(
        `/auth/oauth/${providerKey}/reauth/start`,
        { redirect_path: `${location.pathname}?tab=security` },
        { withCredentials: true },
      )
      if (data?.authorization_url) {
        window.location.assign(data.authorization_url)
      }
    } catch (err) {
      setError(err?.message || t('dashboards:connectedAccounts.connectFailed'))
      setBusyProvider('')
    }
  }

  const handleRequestEmailReauth = async () => {
    setError('')
    setToast('')
    setRequestingEmailReauth(true)
    try {
      await api.post('/auth/email-otp/reauth/request')
      setEmailReauthSent(true)
      setToast(t('auth:emailOtp.codeSentBanner', { email: user?.email || '' }))
    } catch (err) {
      setError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setRequestingEmailReauth(false)
    }
  }

  const handleVerifyEmailReauth = async (e) => {
    e.preventDefault()
    setError('')
    setToast('')
    setVerifyingEmailReauth(true)
    try {
      const { data } = await api.post('/auth/email-otp/reauth/verify', {
        otp_code: emailReauthOtp.trim(),
        totp_code: emailReauthTotp.trim() || null,
      })
      await applySessionTokens(data)
      setEmailReauthSent(false)
      setEmailReauthOtp('')
      setEmailReauthTotp('')
      setToast(t('dashboards:connectedAccounts.reauthSuccess'))
      await loadConnections()
    } catch (err) {
      setError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setVerifyingEmailReauth(false)
    }
  }

  const handleConnectProvider = async (providerKey) => {
    setError('')
    setToast('')
    setBusyProvider(providerKey)
    try {
      const { data } = await api.post(
        `/auth/oauth/${providerKey}/link/start`,
        { redirect_path: `${location.pathname}?tab=security` },
        { withCredentials: true },
      )
      if (data?.authorization_url) {
        window.location.assign(data.authorization_url)
      }
    } catch (err) {
      setError(err?.message || t('dashboards:connectedAccounts.connectFailed'))
      setBusyProvider('')
    }
  }

  const handleConfirmUnlink = async () => {
    if (!unlinkTarget) return
    const target = unlinkTarget
    setUnlinkTarget(null)
    setError('')
    setToast('')
    setBusyProvider(target.provider)
    try {
      const { data } = await api.delete(`/auth/oauth/${target.provider}`)
      setConnData(data)
      await refreshSession()
      setToast(t('dashboards:connectedAccounts.disconnectedToast', { provider: target.display_name }))
      onDataChanged?.()
    } catch (err) {
      setError(err?.message || t('dashboards:connectedAccounts.disconnectFailed'))
    } finally {
      setBusyProvider('')
    }
  }

  const handleSetLocalPassword = async (e) => {
    e.preventDefault()
    setError('')
    setToast('')
    if (newLocalPassword !== confirmLocalPassword) {
      setError(t('auth:errors.passwordMismatch'))
      return
    }
    setSettingLocalPw(true)
    try {
      const { data } = await api.post('/auth/set-password', {
        new_password: newLocalPassword,
        totp_code: localPwTotp.trim() || null,
      })
      await applySessionTokens(data)
      setNewLocalPassword('')
      setConfirmLocalPassword('')
      setLocalPwTotp('')
      setToast(t('dashboards:connectedAccounts.localPasswordSetSuccess'))
      await loadConnections()
      onDataChanged?.()
    } catch (err) {
      setError(err?.message || t('auth:errors.genericFailure'))
    } finally {
      setSettingLocalPw(false)
    }
  }

  const connectedProviders = (connData?.connections || []).filter((c) => c.connected)
  const cannotRemoveFinalMethod = (connData?.auth_methods_count ?? 1) <= 1

  return (
    <div
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs dark:border-slate-700/80 dark:bg-[#162033] space-y-5"
      data-testid="connected-accounts-card"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-300">
            <Link2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="cc-card-title text-base font-bold text-slate-900 dark:text-slate-100">
              {t('dashboards:connectedAccounts.title')}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {t('dashboards:connectedAccounts.subtitle')}
            </p>
          </div>
        </div>

        {connData && (
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ${
              connData.recent_auth_valid
                ? 'border border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-300'
                : 'border border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-950/50 dark:text-amber-200'
            }`}
            data-testid="recent-auth-status"
          >
            <ShieldCheck className="h-3.5 w-3.5" />
            {connData.recent_auth_valid
              ? t('dashboards:connectedAccounts.recentAuthActive')
              : t('dashboards:connectedAccounts.recentAuthRequiredBadge')}
          </span>
        )}
      </div>

      {error && (
        <div className="cc-error-text rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-200">
          {error}
        </div>
      )}

      {toast && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{toast}</span>
        </div>
      )}

      {/* Step-Up Recent Authentication Prompt */}
      {connData && !connData.recent_auth_valid && (
        <div
          className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 dark:border-amber-500/40 dark:bg-amber-950/40 space-y-3"
          data-testid="recent-auth-stepup-box"
        >
          <div className="flex items-start gap-2.5 text-xs text-amber-950 dark:text-amber-200">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
            <div>
              <p className="font-bold">{t('dashboards:connectedAccounts.reauthHeading')}</p>
              <p className="mt-0.5 text-[11px]">{t('dashboards:connectedAccounts.reauthDesc')}</p>
            </div>
          </div>

          {connData.has_password ? (
            <form onSubmit={handleReauthenticatePassword} className="grid gap-2.5 sm:grid-cols-3">
              <input
                type="password"
                required
                value={reauthPassword}
                onChange={(e) => setReauthPassword(e.target.value)}
                placeholder={t('dashboards:security.currentPassword')}
                className="rounded-xl border border-amber-300 bg-white px-3 py-2 text-xs dark:border-slate-600 dark:bg-slate-800"
              />
              {user?.totpEnabled && (
                <input
                  type="text"
                  required
                  value={reauthTotp}
                  onChange={(e) => setReauthTotp(e.target.value)}
                  placeholder={t('dashboards:security.totpCode')}
                  className="rounded-xl border border-amber-300 bg-white px-3 py-2 font-mono text-xs dark:border-slate-600 dark:bg-slate-800"
                />
              )}
              <button
                type="submit"
                disabled={reauthenticating}
                data-testid="reauth-password-submit"
                className="rounded-xl bg-amber-700 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-800 disabled:opacity-60"
              >
                {reauthenticating ? t('common:actions.processing') : t('dashboards:connectedAccounts.confirmIdentityBtn')}
              </button>
            </form>
          ) : (
            <div className="space-y-2.5">
              <div className="flex flex-wrap gap-2">
                {connectedProviders.map((cp) => (
                  <button
                    key={cp.provider}
                    type="button"
                    disabled={!cp.enabled || Boolean(busyProvider)}
                    onClick={() => handleReauthenticateOAuth(cp.provider)}
                    className="inline-flex items-center gap-2 rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-amber-100/60 disabled:opacity-60 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  >
                    {cp.provider === 'microsoft' ? <MicrosoftMark className="h-3.5 w-3.5" /> : <GoogleMark className="h-3.5 w-3.5" />}
                    {t('dashboards:connectedAccounts.reauthWithProvider', { provider: cp.display_name })}
                  </button>
                ))}
                {!emailReauthSent && (
                  <button
                    type="button"
                    disabled={requestingEmailReauth}
                    onClick={handleRequestEmailReauth}
                    data-testid="reauth-email-otp-start"
                    className="inline-flex items-center gap-2 rounded-xl border border-amber-300 bg-white px-3.5 py-2 text-xs font-semibold text-slate-800 hover:bg-amber-100/60 disabled:opacity-60 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100"
                  >
                    <Mail className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
                    {requestingEmailReauth ? t('auth:emailOtp.sendingBtn') : t('auth:emailOtp.reauthWithEmailBtn')}
                  </button>
                )}
              </div>

              {emailReauthSent && (
                <form onSubmit={handleVerifyEmailReauth} className="grid gap-2.5 sm:grid-cols-3">
                  <input
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    required
                    value={emailReauthOtp}
                    onChange={(e) => setEmailReauthOtp(e.target.value.replace(/\D/g, ''))}
                    placeholder={t('auth:emailOtp.codeLabel')}
                    className="rounded-xl border border-amber-300 bg-white px-3 py-2 font-mono text-xs dark:border-slate-600 dark:bg-slate-800"
                  />
                  {user?.totpEnabled && (
                    <input
                      type="text"
                      required
                      value={emailReauthTotp}
                      onChange={(e) => setEmailReauthTotp(e.target.value)}
                      placeholder={t('dashboards:security.totpCode')}
                      className="rounded-xl border border-amber-300 bg-white px-3 py-2 font-mono text-xs dark:border-slate-600 dark:bg-slate-800"
                    />
                  )}
                  <button
                    type="submit"
                    disabled={verifyingEmailReauth}
                    data-testid="reauth-email-otp-submit"
                    className="rounded-xl bg-amber-700 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-800 disabled:opacity-60"
                  >
                    {verifyingEmailReauth ? t('common:actions.processing') : t('dashboards:connectedAccounts.confirmIdentityBtn')}
                  </button>
                </form>
              )}
            </div>
          )}
        </div>
      )}

      {/* Provider Cards */}
      {loading ? (
        <div className="h-24 animate-pulse rounded-xl bg-slate-100 dark:bg-slate-800" />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {(connData?.connections || []).map((item) => {
            const Icon = item.provider === 'microsoft' ? MicrosoftMark : GoogleMark
            const isBusy = busyProvider === item.provider
            const disableDisconnect = !connData?.recent_auth_valid || cannotRemoveFinalMethod || Boolean(busyProvider)
            const disableConnect = !item.enabled || !connData?.recent_auth_valid || Boolean(busyProvider)

            return (
              <div
                key={item.provider}
                data-testid={`oauth-connection-${item.provider}`}
                className="flex flex-col justify-between gap-4 rounded-2xl border border-slate-200 bg-slate-50/60 p-4 dark:border-slate-700 dark:bg-slate-800/60"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900">
                        <Icon className="h-4 w-4" />
                      </div>
                      <div>
                        <p className="text-sm font-bold text-slate-900 dark:text-slate-100">{item.display_name}</p>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          {item.enabled ? t('dashboards:connectedAccounts.oidcReady') : t('dashboards:connectedAccounts.notConfigured')}
                        </p>
                      </div>
                    </div>

                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                        item.connected
                          ? 'bg-emerald-50 text-emerald-700 ring-1 ring-emerald-600/20 dark:bg-emerald-950/60 dark:text-emerald-300'
                          : 'bg-slate-200/70 text-slate-700 dark:bg-slate-700 dark:text-slate-300'
                      }`}
                    >
                      {item.connected
                        ? t('dashboards:connectedAccounts.statusConnected')
                        : t('dashboards:connectedAccounts.statusNotConnected')}
                    </span>
                  </div>

                  {item.connected ? (
                    <div className="space-y-1 text-xs text-slate-600 dark:text-slate-300">
                      <p className="truncate font-medium text-slate-900 dark:text-slate-100" data-ltr="true">
                        {item.provider_email || t('dashboards:connectedAccounts.emailUnavailable')}
                      </p>
                      <p className="text-[11px]">
                        {t('dashboards:connectedAccounts.connectedDate')}:{' '}
                        <span className="font-medium">
                          {item.connected_at ? formatLocalizedDateTime(item.connected_at, activeLang) : '—'}
                        </span>
                      </p>
                      <p className="text-[11px]">
                        {t('dashboards:connectedAccounts.lastLoginDate')}:{' '}
                        <span className="font-medium">
                          {item.last_login_at ? formatLocalizedDateTime(item.last_login_at, activeLang) : '—'}
                        </span>
                      </p>
                    </div>
                  ) : (
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {t('dashboards:connectedAccounts.notConnectedDesc', { provider: item.display_name })}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/70 pt-3 dark:border-slate-700">
                  {item.connected ? (
                    <button
                      type="button"
                      disabled={disableDisconnect}
                      onClick={() => setUnlinkTarget(item)}
                      data-testid={`oauth-disconnect-${item.provider}`}
                      title={
                        cannotRemoveFinalMethod
                          ? t('dashboards:connectedAccounts.cannotRemoveLastHint')
                          : !connData?.recent_auth_valid
                            ? t('dashboards:connectedAccounts.reauthHeading')
                            : ''
                      }
                      className="inline-flex items-center gap-1.5 rounded-xl border border-rose-300 bg-rose-50 px-3.5 py-2 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-rose-500/40 dark:bg-rose-950/50 dark:text-rose-300"
                    >
                      {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Unlink className="h-3.5 w-3.5" />}
                      {t('dashboards:connectedAccounts.disconnectBtn')}
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={disableConnect}
                      onClick={() => handleConnectProvider(item.provider)}
                      data-testid={`oauth-connect-${item.provider}`}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      {isBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Link2 className="h-3.5 w-3.5" />}
                      {t('dashboards:connectedAccounts.connectBtn', { provider: item.display_name })}
                    </button>
                  )}

                  {item.connected && cannotRemoveFinalMethod && (
                    <span className="text-[10px] text-amber-700 dark:text-amber-300">
                      {t('dashboards:connectedAccounts.cannotRemoveLastHint')}
                    </span>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Set Initial Local Password for OAuth-created Passwordless Users */}
      {connData && !connData.has_password && (
        <form
          onSubmit={handleSetLocalPassword}
          className="rounded-2xl border border-indigo-200 bg-indigo-50/40 p-5 dark:border-indigo-500/40 dark:bg-indigo-950/30 space-y-3"
          data-testid="set-local-password-form"
        >
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
            <div>
              <h3 className="text-sm font-bold text-slate-900 dark:text-slate-100">
                {t('dashboards:connectedAccounts.setLocalPasswordTitle')}
              </h3>
              <p className="text-[11px] text-slate-600 dark:text-slate-300">
                {t('dashboards:connectedAccounts.setLocalPasswordDesc')}
              </p>
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                {t('dashboards:security.newPassword')}
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={newLocalPassword}
                onChange={(e) => setNewLocalPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-600 dark:bg-slate-800"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                {t('auth:register.confirmPasswordLabel')}
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={confirmLocalPassword}
                onChange={(e) => setConfirmLocalPassword(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs dark:border-slate-600 dark:bg-slate-800"
              />
            </div>
          </div>

          {user?.totpEnabled && (
            <div className="max-w-xs">
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
                {t('dashboards:security.totpCode')}
              </label>
              <input
                type="text"
                required
                value={localPwTotp}
                onChange={(e) => setLocalPwTotp(e.target.value)}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 font-mono text-xs dark:border-slate-600 dark:bg-slate-800"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={settingLocalPw || !connData.recent_auth_valid}
            data-testid="set-local-password-submit"
            className="inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-indigo-600 dark:hover:bg-indigo-500"
          >
            <Lock className="h-3.5 w-3.5" />
            {settingLocalPw
              ? t('dashboards:shell.languagePrefs.savingBtn')
              : t('dashboards:connectedAccounts.setLocalPasswordBtn')}
          </button>
        </form>
      )}

      <ConfirmModal
        open={Boolean(unlinkTarget)}
        title={t('dashboards:connectedAccounts.disconnectModalTitle', { provider: unlinkTarget?.display_name || '' })}
        description={t('dashboards:connectedAccounts.disconnectModalBody', { provider: unlinkTarget?.display_name || '' })}
        variant="danger"
        onClose={() => setUnlinkTarget(null)}
        onConfirm={handleConfirmUnlink}
      />
    </div>
  )
}
