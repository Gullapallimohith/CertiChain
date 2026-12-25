import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import api from '../services/api'

export const THEME_STORAGE_KEY = 'certichain_theme'
export const DEFAULT_THEME_MODE = 'system'
export const SUPPORTED_THEME_MODES = ['light', 'dark', 'system']

const ThemeContext = createContext(null)

export function normalizeThemeMode(value, fallback = DEFAULT_THEME_MODE) {
  if (!value) return fallback
  const norm = String(value).trim().toLowerCase()
  return SUPPORTED_THEME_MODES.includes(norm) ? norm : fallback
}

function getSystemDarkPreference() {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return false
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

export function resolveEffectiveTheme(mode, systemPrefersDark = getSystemDarkPreference()) {
  const norm = normalizeThemeMode(mode)
  if (norm === 'dark') return 'dark'
  if (norm === 'light') return 'light'
  return systemPrefersDark ? 'dark' : 'light'
}

export function applyDocumentTheme(mode, systemPrefersDark = getSystemDarkPreference()) {
  const norm = normalizeThemeMode(mode)
  const resolved = resolveEffectiveTheme(norm, systemPrefersDark)
  if (typeof document !== 'undefined') {
    const root = document.documentElement
    root.classList.toggle('dark', resolved === 'dark')
    root.classList.toggle('light', resolved === 'light')
    root.dataset.theme = resolved
    root.dataset.themeMode = norm
    root.style.colorScheme = resolved
  }
  return resolved
}

export function ThemeProvider({ children }) {
  const [themeMode, setThemeModeState] = useState(() => {
    try {
      const saved = typeof window !== 'undefined' ? window.localStorage.getItem(THEME_STORAGE_KEY) : null
      return normalizeThemeMode(saved, DEFAULT_THEME_MODE)
    } catch {
      return DEFAULT_THEME_MODE
    }
  })

  const [systemDark, setSystemDark] = useState(() => getSystemDarkPreference())

  const resolvedTheme = useMemo(
    () => applyDocumentTheme(themeMode, systemDark),
    [themeMode, systemDark],
  )

  // Track OS color scheme changes live for System Mode
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return undefined
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    setSystemDark(media.matches)
    const onChange = (event) => setSystemDark(Boolean(event.matches))
    if (typeof media.addEventListener === 'function') {
      media.addEventListener('change', onChange)
      return () => media.removeEventListener('change', onChange)
    }
    media.addListener(onChange)
    return () => media.removeListener(onChange)
  }, [])

  // Listen to AuthContext theme synchronization (login / profile restore / cross-tab)
  useEffect(() => {
    const onSync = (event) => {
      const incoming = normalizeThemeMode(event?.detail?.preferredTheme, DEFAULT_THEME_MODE)
      try {
        window.localStorage.setItem(THEME_STORAGE_KEY, incoming)
      } catch {
        // ignore storage errors
      }
      setThemeModeState(incoming)
    }
    const onStorage = (event) => {
      if (event.key === THEME_STORAGE_KEY && event.newValue) {
        setThemeModeState(normalizeThemeMode(event.newValue, DEFAULT_THEME_MODE))
      }
    }
    window.addEventListener('certichain:theme-sync', onSync)
    window.addEventListener('storage', onStorage)
    return () => {
      window.removeEventListener('certichain:theme-sync', onSync)
      window.removeEventListener('storage', onStorage)
    }
  }, [])

  const setThemeMode = useCallback(async (nextMode, { persistRemote = true } = {}) => {
    const norm = normalizeThemeMode(nextMode, DEFAULT_THEME_MODE)
    try {
      if (typeof window !== 'undefined') {
        window.localStorage.setItem(THEME_STORAGE_KEY, norm)
      }
    } catch {
      // ignore storage quota
    }
    setThemeModeState(norm)

    if (persistRemote && typeof window !== 'undefined' && localStorage.getItem('certichain_access_token')) {
      try {
        await api.patch('/users/me/preferences', { preferred_theme: norm })
        window.dispatchEvent(new CustomEvent('certichain:theme-updated-remote', { detail: { preferredTheme: norm } }))
      } catch (err) {
        if (!err?.canceled) {
          throw err
        }
      }
    }
    return norm
  }, [])

  const value = useMemo(
    () => ({
      themeMode,
      resolvedTheme,
      isDark: resolvedTheme === 'dark',
      systemTheme: systemDark ? 'dark' : 'light',
      setThemeMode,
    }),
    [themeMode, resolvedTheme, systemDark, setThemeMode],
  )

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme() {
  const ctx = useContext(ThemeContext)
  if (!ctx) {
    throw new Error('useTheme must be used inside ThemeProvider')
  }
  return ctx
}
