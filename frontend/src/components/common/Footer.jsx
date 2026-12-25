import { Link } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'

export default function Footer() {
  const { t } = useTranslation('common')
  const year = new Date().getFullYear()

  return (
    <footer className="border-t border-slate-200 bg-slate-950 text-slate-300 dark:border-slate-800 dark:bg-[#080D1A]">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-4">
          <div className="md:col-span-2">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
                <ShieldCheck className="h-5 w-5" />
              </div>
              <div>
                <span className="text-lg font-bold text-white">{t('brand.name')}</span>
                <p className="text-xs text-slate-400">{t('brand.tagline')}</p>
              </div>
            </div>
            <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-400">
              {t('footer.description')}
            </p>
            <p className="mt-3 text-xs text-slate-500">{t('footer.accreditationNotice')}</p>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              {t('footer.platformHeading')}
            </h4>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li>
                <Link to="/verify" className="text-slate-400 hover:text-white">
                  {t('footer.publicVerifier')}
                </Link>
              </li>
              <li>
                <Link to="/receipts" className="text-slate-400 hover:text-white">
                  {t('footer.receiptValidator')}
                </Link>
              </li>
              <li>
                <Link to="/institutions" className="text-slate-400 hover:text-white">
                  {t('footer.institutionDirectory')}
                </Link>
              </li>
              <li>
                <Link to="/about" className="text-slate-400 hover:text-white">
                  {t('footer.aboutPlatform')}
                </Link>
              </li>
              <li>
                <Link to="/faq" className="text-slate-400 hover:text-white">
                  {t('footer.faqSupport')}
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
              {t('footer.accessHeading')}
            </h4>
            <ul className="mt-4 space-y-2.5 text-sm">
              <li>
                <Link to="/register-institution" className="text-slate-400 hover:text-white">
                  {t('footer.registerInst')}
                </Link>
              </li>
              <li>
                <Link to="/register" className="text-slate-400 hover:text-white">
                  {t('footer.studentEmployerSignup')}
                </Link>
              </li>
              <li>
                <Link to="/login" className="text-slate-400 hover:text-white">
                  {t('footer.accountLogin')}
                </Link>
              </li>
              <li>
                <Link to="/contact" className="text-slate-400 hover:text-white">
                  {t('footer.contactUs')}
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-4 border-t border-slate-800 pt-6 text-xs text-slate-500 sm:flex-row">
          <p>{t('footer.copyright', { year })}</p>
          <div className="flex flex-wrap items-center gap-4">
            <Link to="/privacy" className="hover:text-white">
              {t('footer.privacyPolicy')}
            </Link>
            <Link to="/terms" className="hover:text-white">
              {t('footer.termsOfUse')}
            </Link>
            <span>{t('footer.privacyNotice')}</span>
          </div>
        </div>
      </div>
    </footer>
  )
}
