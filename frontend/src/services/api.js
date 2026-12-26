import axios from 'axios'
import { DEFAULT_LANGUAGE, LANGUAGE_STORAGE_KEY, normalizeLanguageCode } from '../i18n/languages'

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api'
export const IS_PHASE2_UI_PREVIEW = import.meta.env.VITE_PREVIEW_MODE !== 'false'

let sessionAbortController = new AbortController()

/**
 * Aborts all in-flight authenticated requests when logging out or switching sessions
 * so revoked JWTs never produce spurious 401 console errors.
 */
export function abortAndResetSessionRequests() {
  sessionAbortController.abort()
  sessionAbortController = new AbortController()
}

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 20000,
  headers: {
    'Content-Type': 'application/json',
  },
})

const PUBLIC_ROUTE_PREFIXES = [
  '/auth/login',
  '/auth/register',
  '/auth/register-institution',
  '/auth/logout',
  '/auth/accept-invite',
  '/auth/accept-representative-invite',
  '/auth/forgot-password',
  '/auth/reset-password',
  '/auth/refresh',
  '/auth/email-otp/request',
  '/auth/email-otp/verify',
  '/auth/email-otp/mfa-verify',
  '/auth/email-otp/onboarding/complete',
  '/auth/email-otp/onboarding/institution',
  '/auth/oauth/providers',
  '/auth/oauth/google/start',
  '/auth/oauth/microsoft/start',
  '/auth/oauth/exchange',
  '/auth/oauth/mfa-verify',
  '/auth/oauth/onboarding/complete',
  '/auth/oauth/onboarding/institution',
  '/verifications/public',
  '/blockchain/health',
  '/blockchain/config',
  '/institutions/approved/public',
  '/i18n',
  '/health',
]

api.interceptors.request.use((config) => {
  try {
    const activeLang = normalizeLanguageCode(
      typeof window !== 'undefined' ? window.localStorage.getItem(LANGUAGE_STORAGE_KEY) : null,
      DEFAULT_LANGUAGE,
    )
    config.headers['X-CertiChain-Lang'] = activeLang
  } catch {
    config.headers['X-CertiChain-Lang'] = DEFAULT_LANGUAGE
  }

  if (config._skipSessionAbort) {
    return config
  }
  const token = localStorage.getItem('certichain_access_token')
  const url = String(config.url || '')
  const isPublic = PUBLIC_ROUTE_PREFIXES.some((prefix) => url.startsWith(prefix))
  if (!token && !isPublic) {
    return Promise.reject({
      status: 0,
      canceled: true,
      message: 'Session cleared before request dispatch.',
    })
  }
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
    if (!config.signal) {
      config.signal = sessionAbortController.signal
    }
  }
  return config
})

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (axios.isCancel(error) || error.code === 'ERR_CANCELED') {
      return Promise.reject({
        status: 0,
        canceled: true,
        message: 'Request canceled due to session change.',
        isNetworkError: false,
      })
    }

    const status = error.response?.status || 0
    if (status === 401 && localStorage.getItem('certichain_access_token')) {
      localStorage.removeItem('certichain_access_token')
      abortAndResetSessionRequests()
      window.dispatchEvent(new Event('certichain:unauthorized'))
    }

    const detail = error.response?.data?.detail
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg || JSON.stringify(item)).join('; ')
      : detail || error.message || 'Backend API request failed.'

    return Promise.reject({
      status,
      canceled: false,
      message,
      isNetworkError: !error.response,
    })
  },
)

export async function fetchProtectedBlobUrl(path) {
  const response = await api.get(path, { responseType: 'blob' })
  return URL.createObjectURL(response.data)
}

export default api
