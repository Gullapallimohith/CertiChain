import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import api, { IS_PHASE2_UI_PREVIEW, abortAndResetSessionRequests } from '../services/api'
import { PREVIEW_USERS } from '../data/previewFixtures'
import { changeAppLanguage } from '../i18n'
import { DEFAULT_LANGUAGE, LANGUAGE_STORAGE_KEY, normalizeLanguageCode } from '../i18n/languages'
import { DEFAULT_THEME_MODE, THEME_STORAGE_KEY, normalizeThemeMode } from './ThemeContext'

const AuthContext = createContext(null)

function syncThemeState(preferredTheme) {
  const normTheme = normalizeThemeMode(preferredTheme, DEFAULT_THEME_MODE)
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent('certichain:theme-sync', { detail: { preferredTheme: normTheme } }))
  }
  return normTheme
}

function normalizeUserSummary(raw) {
  if (!raw) return null
  return {
    id: raw.id,
    email: raw.email,
    fullName: raw.full_name,
    role: raw.role,
    isActive: raw.is_active,
    preferredLanguage: normalizeLanguageCode(raw.preferred_language, DEFAULT_LANGUAGE),
    preferredTheme: normalizeThemeMode(raw.preferred_theme, DEFAULT_THEME_MODE),
    lastLoginAt: raw.last_login_at,
    institutionId: raw.institution_id || null,
    institutionStatus: raw.institution_status || null,
    canIssueCertificates: Boolean(raw.can_issue_certificates),
    totpEnabled: Boolean(raw.totp_enabled),
    hasPassword: raw.has_password !== false,
    connectedProviders: Array.isArray(raw.connected_providers) ? raw.connected_providers : [],
  }
}

export function AuthProvider({ children }) {
  const [previewRole, setPreviewRole] = useState('STUDENT')
  const [previewInstitutionStatus, setPreviewInstitutionStatus] = useState('APPROVED')
  const [authenticatedUser, setAuthenticatedUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(() => Boolean(localStorage.getItem('certichain_access_token')))

  const refreshSession = useCallback(async () => {
    const token = localStorage.getItem('certichain_access_token')
    if (!token) {
      setAuthenticatedUser(null)
      setAuthLoading(false)
      return null
    }
    try {
      const { data } = await api.get('/auth/me')
      const normalized = normalizeUserSummary(data)
      setAuthenticatedUser(normalized)
      if (normalized?.preferredLanguage) {
        await changeAppLanguage(normalized.preferredLanguage)
      }
      if (normalized?.preferredTheme) {
        syncThemeState(normalized.preferredTheme)
      }
      return normalized
    } catch {
      localStorage.removeItem('certichain_access_token')
      setAuthenticatedUser(null)
      return null
    } finally {
      setAuthLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshSession()
    const handleUnauthorized = () => {
      setAuthenticatedUser(null)
      setAuthLoading(false)
    }
    const handleThemeRemoteUpdated = (event) => {
      const nextTheme = normalizeThemeMode(event?.detail?.preferredTheme, DEFAULT_THEME_MODE)
      setAuthenticatedUser((prev) => (prev ? { ...prev, preferredTheme: nextTheme } : prev))
    }
    window.addEventListener('certichain:unauthorized', handleUnauthorized)
    window.addEventListener('certichain:theme-updated-remote', handleThemeRemoteUpdated)
    return () => {
      window.removeEventListener('certichain:unauthorized', handleUnauthorized)
      window.removeEventListener('certichain:theme-updated-remote', handleThemeRemoteUpdated)
    }
  }, [refreshSession])

  const applySessionTokens = useCallback(async (data) => {
    abortAndResetSessionRequests()
    if (data?.access_token) {
      localStorage.setItem('certichain_access_token', data.access_token)
    }
    if (data?.refresh_token) {
      localStorage.setItem('certichain_refresh_token', data.refresh_token)
    }
    const normalized = normalizeUserSummary(data?.user)
    setAuthenticatedUser(normalized)
    if (normalized?.preferredLanguage) {
      await changeAppLanguage(normalized.preferredLanguage)
    }
    if (normalized?.preferredTheme) {
      syncThemeState(normalized.preferredTheme)
    }
    return normalized
  }, [])

  const login = useCallback(
    async (email, password, mfa = {}) => {
      abortAndResetSessionRequests()
      const payload = { email, password }
      if (mfa.totpCode) payload.totp_code = mfa.totpCode
      if (mfa.recoveryCode) payload.recovery_code = mfa.recoveryCode
      const { data } = await api.post('/auth/login', payload)
      return applySessionTokens(data)
    },
    [applySessionTokens],
  )

  const registerInstitution = useCallback(async (payload) => {
    const activeLang = normalizeLanguageCode(
      typeof window !== 'undefined' ? window.localStorage.getItem(LANGUAGE_STORAGE_KEY) : null,
      DEFAULT_LANGUAGE,
    )
    const activeTheme = normalizeThemeMode(
      typeof window !== 'undefined' ? window.localStorage.getItem(THEME_STORAGE_KEY) : null,
      DEFAULT_THEME_MODE,
    )
    const { data } = await api.post('/auth/register-institution', {
      preferred_language: activeLang,
      preferred_theme: activeTheme,
      ...payload,
    })
    if (data.access_token) {
      localStorage.setItem('certichain_access_token', data.access_token)
    }
    const normalized = normalizeUserSummary(data.user)
    setAuthenticatedUser(normalized)
    if (normalized?.preferredLanguage) {
      await changeAppLanguage(normalized.preferredLanguage)
    }
    if (normalized?.preferredTheme) {
      syncThemeState(normalized.preferredTheme)
    }
    return { user: normalized, raw: data }
  }, [])

  const acceptRepresentativeInvite = useCallback(async (token, password) => {
    const { data } = await api.post('/auth/accept-representative-invite', { token, password })
    if (data.access_token) {
      localStorage.setItem('certichain_access_token', data.access_token)
    }
    const normalized = normalizeUserSummary(data.user)
    setAuthenticatedUser(normalized)
    if (normalized?.preferredLanguage) {
      await changeAppLanguage(normalized.preferredLanguage)
    }
    if (normalized?.preferredTheme) {
      syncThemeState(normalized.preferredTheme)
    }
    return normalized
  }, [])

  const updatePreferredLanguage = useCallback(
    async (nextLang, { persistRemote = true } = {}) => {
      const norm = normalizeLanguageCode(nextLang, DEFAULT_LANGUAGE)
      const meta = await changeAppLanguage(norm)
      if (persistRemote && authenticatedUser) {
        try {
          await api.patch('/users/me/preferences', { preferred_language: norm })
          setAuthenticatedUser((prev) => (prev ? { ...prev, preferredLanguage: norm } : prev))
        } catch (err) {
          if (!err?.canceled) {
            throw err
          }
        }
      }
      return meta
    },
    [authenticatedUser],
  )

  const logout = useCallback(async () => {
    const existingToken = localStorage.getItem('certichain_access_token')
    const existingRefresh = localStorage.getItem('certichain_refresh_token')
    // Clear client session and cancel in-flight authenticated requests synchronously first
    localStorage.removeItem('certichain_access_token')
    localStorage.removeItem('certichain_refresh_token')
    setAuthenticatedUser(null)
    setPreviewRole('STUDENT')
    setAuthLoading(false)
    abortAndResetSessionRequests()
    try {
      if (existingToken) {
        await api.post(
          '/auth/logout',
          existingRefresh ? { refresh_token: existingRefresh } : {},
          {
            _skipSessionAbort: true,
            headers: { Authorization: `Bearer ${existingToken}` },
          },
        )
      }
    } catch {
      // Server revocation best-effort; local session is already cleared
    }
  }, [])

  const value = useMemo(() => {
    const activePreviewUser =
      previewRole === 'INSTITUTION'
        ? { ...PREVIEW_USERS.INSTITUTION, institutionStatus: previewInstitutionStatus }
        : PREVIEW_USERS[previewRole]

    return {
      isAuthenticated: Boolean(authenticatedUser),
      authLoading,
      isPreviewMode: IS_PHASE2_UI_PREVIEW && !authenticatedUser,
      user: authenticatedUser || activePreviewUser,
      authenticatedUser,
      previewRole,
      setPreviewRole,
      previewInstitutionStatus,
      setPreviewInstitutionStatus,
      login,
      applySessionTokens,
      registerInstitution,
      acceptRepresentativeInvite,
      refreshSession,
      updatePreferredLanguage,
      logout,
      clearAuth: logout,
    }
  }, [
    authenticatedUser,
    authLoading,
    previewRole,
    previewInstitutionStatus,
    login,
    applySessionTokens,
    registerInstitution,
    acceptRepresentativeInvite,
    refreshSession,
    updatePreferredLanguage,
    logout,
  ])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return ctx
}
