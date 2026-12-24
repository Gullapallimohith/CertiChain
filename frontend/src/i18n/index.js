import {
  DEFAULT_LANGUAGE,
  LANGUAGE_STORAGE_KEY,
  SUPPORTED_LANGUAGE_CODES,
  getLanguageMeta,
  normalizeLanguageCode,
  syncDocumentLanguageAttributes,
} from './languages'

import commonEn from '../locales/en/common.json'
import publicEn from '../locales/en/public.json'
import authEn from '../locales/en/auth.json'
import verifyEn from '../locales/en/verify.json'
import dashboardsEn from '../locales/en/dashboards.json'

import commonHi from '../locales/hi/common.json'
import publicHi from '../locales/hi/public.json'
import authHi from '../locales/hi/auth.json'
import verifyHi from '../locales/hi/verify.json'
import dashboardsHi from '../locales/hi/dashboards.json'

import commonTe from '../locales/te/common.json'
import publicTe from '../locales/te/public.json'
import authTe from '../locales/te/auth.json'
import verifyTe from '../locales/te/verify.json'
import dashboardsTe from '../locales/te/dashboards.json'

import commonTa from '../locales/ta/common.json'
import publicTa from '../locales/ta/public.json'
import authTa from '../locales/ta/auth.json'
import verifyTa from '../locales/ta/verify.json'
import dashboardsTa from '../locales/ta/dashboards.json'

import commonKn from '../locales/kn/common.json'
import publicKn from '../locales/kn/public.json'
import authKn from '../locales/kn/auth.json'
import verifyKn from '../locales/kn/verify.json'
import dashboardsKn from '../locales/kn/dashboards.json'

import commonMl from '../locales/ml/common.json'
import publicMl from '../locales/ml/public.json'
import authMl from '../locales/ml/auth.json'
import verifyMl from '../locales/ml/verify.json'
import dashboardsMl from '../locales/ml/dashboards.json'

import commonMr from '../locales/mr/common.json'
import publicMr from '../locales/mr/public.json'
import authMr from '../locales/mr/auth.json'
import verifyMr from '../locales/mr/verify.json'
import dashboardsMr from '../locales/mr/dashboards.json'

import commonBn from '../locales/bn/common.json'
import publicBn from '../locales/bn/public.json'
import authBn from '../locales/bn/auth.json'
import verifyBn from '../locales/bn/verify.json'
import dashboardsBn from '../locales/bn/dashboards.json'

import commonGu from '../locales/gu/common.json'
import publicGu from '../locales/gu/public.json'
import authGu from '../locales/gu/auth.json'
import verifyGu from '../locales/gu/verify.json'
import dashboardsGu from '../locales/gu/dashboards.json'

import commonUr from '../locales/ur/common.json'
import publicUr from '../locales/ur/public.json'
import authUr from '../locales/ur/auth.json'
import verifyUr from '../locales/ur/verify.json'
import dashboardsUr from '../locales/ur/dashboards.json'

import i18n from 'i18next'
import LanguageDetector from 'i18next-browser-languagedetector'
import { initReactI18next } from 'react-i18next'

export const resources = {
  en: { common: commonEn, public: publicEn, auth: authEn, verify: verifyEn, dashboards: dashboardsEn },
  hi: { common: commonHi, public: publicHi, auth: authHi, verify: verifyHi, dashboards: dashboardsHi },
  te: { common: commonTe, public: publicTe, auth: authTe, verify: verifyTe, dashboards: dashboardsTe },
  ta: { common: commonTa, public: publicTa, auth: authTa, verify: verifyTa, dashboards: dashboardsTa },
  kn: { common: commonKn, public: publicKn, auth: authKn, verify: verifyKn, dashboards: dashboardsKn },
  ml: { common: commonMl, public: publicMl, auth: authMl, verify: verifyMl, dashboards: dashboardsMl },
  mr: { common: commonMr, public: publicMr, auth: authMr, verify: verifyMr, dashboards: dashboardsMr },
  bn: { common: commonBn, public: publicBn, auth: authBn, verify: verifyBn, dashboards: dashboardsBn },
  gu: { common: commonGu, public: publicGu, auth: authGu, verify: verifyGu, dashboards: dashboardsGu },
  ur: { common: commonUr, public: publicUr, auth: authUr, verify: verifyUr, dashboards: dashboardsUr },
}

const storedLang = (() => {
  try {
    return typeof window !== 'undefined' ? window.localStorage.getItem(LANGUAGE_STORAGE_KEY) : null
  } catch {
    return null
  }
})()

i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources,
    lng: storedLang ? normalizeLanguageCode(storedLang, DEFAULT_LANGUAGE) : undefined,
    fallbackLng: DEFAULT_LANGUAGE,
    supportedLngs: SUPPORTED_LANGUAGE_CODES,
    nonExplicitSupportedLngs: true,
    load: 'languageOnly',
    ns: ['common', 'public', 'auth', 'verify', 'dashboards'],
    defaultNS: 'common',
    detection: {
      order: ['localStorage', 'navigator', 'htmlTag'],
      lookupLocalStorage: LANGUAGE_STORAGE_KEY,
      caches: ['localStorage'],
    },
    interpolation: {
      escapeValue: false,
    },
    react: {
      useSuspense: false,
    },
  })

syncDocumentLanguageAttributes(i18n.resolvedLanguage || i18n.language || DEFAULT_LANGUAGE)

i18n.on('languageChanged', (nextLang) => {
  const norm = normalizeLanguageCode(nextLang, DEFAULT_LANGUAGE)
  try {
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, norm)
    }
  } catch {
    // ignore storage restriction
  }
  syncDocumentLanguageAttributes(norm)
})

export function changeAppLanguage(nextLang) {
  const norm = normalizeLanguageCode(nextLang, DEFAULT_LANGUAGE)
  return i18n.changeLanguage(norm).then(() => getLanguageMeta(norm))
}

export default i18n
