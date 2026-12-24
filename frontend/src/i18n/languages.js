export const DEFAULT_LANGUAGE = 'en'
export const LANGUAGE_STORAGE_KEY = 'certichain_lang'

export const SUPPORTED_LANGUAGES = [
  {
    code: 'en',
    name: 'English',
    nativeName: 'English',
    region: 'International',
    dir: 'ltr',
    intlLocale: 'en-US',
    fontFamily: "'Noto Sans', Inter, system-ui, sans-serif",
  },
  {
    code: 'hi',
    name: 'Hindi',
    nativeName: 'हिन्दी',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'hi-IN',
    fontFamily: "'Noto Sans Devanagari', 'Noto Sans', sans-serif",
  },
  {
    code: 'te',
    name: 'Telugu',
    nativeName: 'తెలుగు',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'te-IN',
    fontFamily: "'Noto Sans Telugu', 'Noto Sans', sans-serif",
  },
  {
    code: 'ta',
    name: 'Tamil',
    nativeName: 'தமிழ்',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'ta-IN',
    fontFamily: "'Noto Sans Tamil', 'Noto Sans', sans-serif",
  },
  {
    code: 'kn',
    name: 'Kannada',
    nativeName: 'ಕನ್ನಡ',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'kn-IN',
    fontFamily: "'Noto Sans Kannada', 'Noto Sans', sans-serif",
  },
  {
    code: 'ml',
    name: 'Malayalam',
    nativeName: 'മലയാളം',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'ml-IN',
    fontFamily: "'Noto Sans Malayalam', 'Noto Sans', sans-serif",
  },
  {
    code: 'mr',
    name: 'Marathi',
    nativeName: 'मराठी',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'mr-IN',
    fontFamily: "'Noto Sans Devanagari', 'Noto Sans', sans-serif",
  },
  {
    code: 'bn',
    name: 'Bengali',
    nativeName: 'বাংলা',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'bn-IN',
    fontFamily: "'Noto Sans Bengali', 'Noto Sans', sans-serif",
  },
  {
    code: 'gu',
    name: 'Gujarati',
    nativeName: 'ગુજરાતી',
    region: 'India',
    dir: 'ltr',
    intlLocale: 'gu-IN',
    fontFamily: "'Noto Sans Gujarati', 'Noto Sans', sans-serif",
  },
  {
    code: 'ur',
    name: 'Urdu',
    nativeName: 'اردو',
    region: 'South Asia',
    dir: 'rtl',
    intlLocale: 'ur-PK',
    fontFamily: "'Noto Nastaliq Urdu', 'Noto Sans Arabic', 'Noto Sans', sans-serif",
  },
]

const BY_CODE = Object.fromEntries(SUPPORTED_LANGUAGES.map((item) => [item.code, item]))

export const SUPPORTED_LANGUAGE_CODES = SUPPORTED_LANGUAGES.map((item) => item.code)

export function isSupportedLanguage(code) {
  if (!code) return false
  const base = String(code).trim().toLowerCase().replace('_', '-').split('-')[0]
  return Boolean(BY_CODE[base])
}

export function normalizeLanguageCode(code, fallback = DEFAULT_LANGUAGE) {
  if (!code) return fallback
  const base = String(code).trim().toLowerCase().replace('_', '-').split('-')[0]
  return BY_CODE[base] ? base : fallback
}

export function getLanguageMeta(code) {
  const norm = normalizeLanguageCode(code)
  return BY_CODE[norm] || BY_CODE[DEFAULT_LANGUAGE]
}

export function syncDocumentLanguageAttributes(code) {
  if (typeof document === 'undefined') return
  const meta = getLanguageMeta(code)
  const root = document.documentElement
  root.setAttribute('lang', meta.code)
  root.setAttribute('dir', meta.dir)
  root.dataset.certichainLang = meta.code
  if (document.body) {
    document.body.style.fontFamily = meta.fontFamily
  }
}
