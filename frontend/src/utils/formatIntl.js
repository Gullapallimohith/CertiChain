import { DEFAULT_LANGUAGE, getLanguageMeta } from '../i18n/languages'

export function formatLocalizedDate(value, lang = DEFAULT_LANGUAGE, options = {}) {
  if (!value) return '—'
  try {
    const dt = value instanceof Date ? value : new Date(value)
    if (Number.isNaN(dt.getTime())) return String(value)
    const meta = getLanguageMeta(lang)
    return new Intl.DateTimeFormat(meta.intlLocale, {
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      ...options,
    }).format(dt)
  } catch {
    return String(value)
  }
}

export function formatLocalizedDateTime(value, lang = DEFAULT_LANGUAGE, { utc = false } = {}) {
  if (!value) return '—'
  try {
    const dt = value instanceof Date ? value : new Date(value)
    if (Number.isNaN(dt.getTime())) return String(value)
    const meta = getLanguageMeta(lang)
    const formatted = new Intl.DateTimeFormat(meta.intlLocale, {
      year: 'numeric',
      month: 'short',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: utc ? '2-digit' : undefined,
      timeZone: utc ? 'UTC' : undefined,
      hour12: !utc,
    }).format(dt)
    return utc ? `${formatted} UTC` : formatted
  } catch {
    return String(value)
  }
}

export function formatLocalizedNumber(value, lang = DEFAULT_LANGUAGE, options = {}) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '0'
  try {
    const meta = getLanguageMeta(lang)
    return new Intl.NumberFormat(meta.intlLocale, options).format(Number(value))
  } catch {
    return String(value)
  }
}
