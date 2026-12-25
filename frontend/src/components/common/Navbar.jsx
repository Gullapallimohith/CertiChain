import { useState } from 'react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { ShieldCheck, Menu, X, QrCode, LayoutDashboard, LogIn, LogOut, Building2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../../context/AuthContext'
import LanguageSelector from './LanguageSelector'
import ThemeSelector from './ThemeSelector'

const ROLE_DASHBOARD_PATH = {
  SUPER_ADMIN: '/dashboard/admin',
  INSTITUTION: '/dashboard/institution',
  STUDENT: '/dashboard/student',
  EMPLOYER: '/dashboard/employer',
}

export default function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false)
  const { user, isAuthenticated, logout } = useAuth()
  const { t } = useTranslation('common')
  const navigate = useNavigate()

  const navLinkClass = ({ isActive }) =>
    `cc-nav-text rounded-lg px-1.5 py-0.5 text-[13px] font-medium whitespace-nowrap transition ${
      isActive
        ? 'text-indigo-600 dark:text-indigo-400'
        : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
    }`

  const handleLogout = async () => {
    await logout()
    setMobileOpen(false)
    navigate('/')
  }

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/80 bg-white/90 backdrop-blur-md dark:border-slate-800 dark:bg-[#0B1120]/90">
      <div className="mx-auto flex min-h-16 max-w-[94rem] items-center justify-between gap-2 sm:gap-3 px-3 sm:px-6 lg:px-8 py-1.5">
        <Link to="/" className="flex shrink-0 items-center gap-2 sm:gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div className="leading-tight">
            <span className="text-base font-bold text-slate-900 dark:text-slate-100">{t('brand.name')}</span>
            <span className="hidden xs:block sm:block max-w-[10.5rem] truncate text-[10px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">
              {t('nav.verify')}
            </span>
          </div>
        </Link>

        <nav className="hidden min-w-0 flex-wrap items-center justify-center gap-x-3 gap-y-1 xl:flex">
          <NavLink to="/about" className={navLinkClass}>
            {t('nav.about')}
          </NavLink>
          <NavLink to="/institutions" className={navLinkClass}>
            {t('nav.institutions')}
          </NavLink>
          <NavLink to="/verify" className={navLinkClass}>
            <span className="inline-flex items-center gap-1.5">
              <QrCode className="h-4 w-4 shrink-0" />
              {t('nav.verify')}
            </span>
          </NavLink>
          <NavLink to="/register-institution" className={navLinkClass}>
            <span className="inline-flex items-center gap-1.5">
              <Building2 className="h-4 w-4 shrink-0" />
              {t('nav.registerInstitution')}
            </span>
          </NavLink>
          <NavLink to="/faq" className={navLinkClass}>
            {t('nav.faq')}
          </NavLink>
        </nav>

        <div className="hidden shrink-0 items-center gap-2 xl:flex">
          <ThemeSelector compact />
          <LanguageSelector compact />
          {isAuthenticated ? (
            <>
              <Link
                to={ROLE_DASHBOARD_PATH[user.role] || '/'}
                className="cc-btn-text inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <LayoutDashboard className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                {t('nav.dashboard')}
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="cc-btn-text inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl bg-slate-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-indigo-600 dark:hover:bg-indigo-500"
              >
                <LogOut className="h-4 w-4" />
                {t('nav.logout')}
              </button>
            </>
          ) : (
            <>
              <Link
                to="/register"
                className="cc-btn-text shrink-0 whitespace-nowrap rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                {t('nav.getStarted')}
              </Link>
              <Link
                to="/login"
                className="cc-btn-text inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-xl bg-indigo-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition hover:bg-indigo-700 dark:bg-indigo-500 dark:hover:bg-indigo-400"
              >
                <LogIn className="h-4 w-4" />
                {t('nav.login')}
              </Link>
            </>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2 xl:hidden">
          <ThemeSelector compact />
          <LanguageSelector compact />
          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
            aria-label={mobileOpen ? t('nav.closeMenu') : t('nav.openMenu')}
          >
            {mobileOpen ? <X className="h-6 w-6" /> : <Menu className="h-6 w-6" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="border-t border-slate-200 bg-white px-4 py-4 dark:border-slate-800 dark:bg-[#111827] xl:hidden">
          <div className="flex flex-col gap-2.5">
            <Link
              to="/"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.home')}
            </Link>
            <Link
              to="/about"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.about')}
            </Link>
            <Link
              to="/institutions"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.institutions')}
            </Link>
            <Link
              to="/verify"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-indigo-600 hover:bg-indigo-50"
            >
              {t('nav.verify')}
            </Link>
            <Link
              to="/receipts"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.validateReceipt')}
            </Link>
            <Link
              to="/register-institution"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.registerInstitution')}
            </Link>
            <Link
              to="/faq"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.faq')}
            </Link>
            <Link
              to="/contact"
              onClick={() => setMobileOpen(false)}
              className="rounded-lg px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.contact')}
            </Link>
            <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-3">
              {isAuthenticated ? (
                <>
                  <Link
                    to={ROLE_DASHBOARD_PATH[user.role] || '/'}
                    onClick={() => setMobileOpen(false)}
                    className="rounded-xl border border-slate-200 px-3 py-2 text-center text-sm font-medium text-slate-700"
                  >
                    {t('nav.dashboard')}
                  </Link>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="rounded-xl bg-slate-900 px-3 py-2 text-center text-sm font-semibold text-white"
                  >
                    {t('nav.logout')}
                  </button>
                </>
              ) : (
                <>
                  <Link
                    to="/login"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-xl border border-slate-200 px-3 py-2 text-center text-sm font-medium text-slate-700"
                  >
                    {t('nav.login')}
                  </Link>
                  <Link
                    to="/register"
                    onClick={() => setMobileOpen(false)}
                    className="rounded-xl bg-indigo-600 px-3 py-2 text-center text-sm font-semibold text-white"
                  >
                    {t('nav.getStarted')}
                  </Link>
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  )
}
