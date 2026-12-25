import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  ShieldCheck,
  Menu,
  X,
  LogOut,
  ExternalLink,
  UserCheck,
  ChevronRight,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useAuth } from '../context/AuthContext'
import PreviewModeBanner from '../components/common/PreviewModeBanner'
import StatusBadge from '../components/common/StatusBadge'
import NotificationBell from '../components/common/NotificationBell'
import LanguageSelector from '../components/common/LanguageSelector'
import ThemeSelector from '../components/common/ThemeSelector'

const PREVIEW_ROLE_LINKS = [
  { role: 'STUDENT', path: '/dashboard/student' },
  { role: 'EMPLOYER', path: '/dashboard/employer' },
]

export default function DashboardLayout({
  roleTitle,
  roleSubtitle,
  navItems,
  activeTab,
  onSelectTab,
  children,
}) {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const { user, isAuthenticated, isPreviewMode, previewRole, setPreviewRole, logout } = useAuth()
  const { t } = useTranslation('common')
  const navigate = useNavigate()

  const handleRoleSwitch = (target) => {
    setPreviewRole(target.role)
    navigate(target.path)
    setSidebarOpen(false)
  }

  const handleLogout = async () => {
    navigate('/login', { replace: true })
    await logout()
  }

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-[#0B1120]">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 dark:bg-slate-950/75 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 start-0 z-50 flex w-72 flex-col border-e border-slate-200 bg-white transition-transform dark:border-slate-800 dark:bg-[#111827] lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full rtl:translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-200 px-5">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <span className="text-base font-bold text-slate-900">{t('brand.name')}</span>
              <span className="block text-[11px] font-medium text-slate-500">{roleTitle}</span>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 lg:hidden"
            aria-label={t('nav.closeMenu')}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          {navItems.map((item) => {
            const Icon = item.icon
            const isActive = activeTab === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onSelectTab(item.id)
                  setSidebarOpen(false)
                }}
                className={`cc-nav-text flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-start text-sm font-medium transition ${
                  isActive
                    ? 'bg-indigo-50 text-indigo-700 dark:bg-indigo-950/70 dark:text-indigo-300'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white'
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon className={`h-4 w-4 shrink-0 ${isActive ? 'text-indigo-600 dark:text-indigo-400' : 'text-slate-400 dark:text-slate-400'}`} />
                  {item.label}
                </span>
                {item.badge !== undefined && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                      isActive ? 'bg-indigo-600 text-white' : 'bg-slate-200 text-slate-700'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        <div className="border-t border-slate-200 p-4 space-y-3">
          {isPreviewMode && !isAuthenticated && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-2.5">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                {t('preview.switchRoleLabel')}
              </p>
              <div className="mt-2 grid grid-cols-1 gap-1.5">
                {PREVIEW_ROLE_LINKS.map((item) => (
                  <button
                    key={item.role}
                    type="button"
                    onClick={() => handleRoleSwitch(item)}
                    className={`rounded-lg px-2 py-1.5 text-xs font-medium transition ${
                      previewRole === item.role
                        ? 'bg-indigo-600 text-white'
                        : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-100'
                    }`}
                  >
                    {t(`roles.${item.role}`)}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between rounded-xl bg-slate-50 px-3 py-2.5">
            <div className="min-w-0">
              <p className="truncate text-sm font-semibold text-slate-900">{user.fullName}</p>
              <p className="truncate text-xs text-slate-500" data-ltr="true">{user.email}</p>
            </div>
            <UserCheck className="h-4 w-4 shrink-0 text-indigo-600" />
          </div>

          <div className="flex items-center gap-2">
            <Link
              to="/verify"
              className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              {t('nav.verify')}
              <ExternalLink className="h-3.5 w-3.5" />
            </Link>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
              title={t('nav.logout')}
            >
              <LogOut className="h-3.5 w-3.5" />
              {isAuthenticated ? t('nav.logout') : ''}
            </button>
          </div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex min-h-16 flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/90 px-4 py-2 backdrop-blur-md sm:px-6 lg:px-8">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-xl p-2 text-slate-600 hover:bg-slate-100 lg:hidden"
              aria-label={t('nav.openMenu')}
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-xs leading-relaxed text-slate-500">
                <span className="truncate py-0.5">{roleTitle}</span>
                <ChevronRight className="h-3.5 w-3.5 shrink-0 rtl:rotate-180" />
                <span className="truncate py-0.5 font-medium text-slate-800">
                  {navItems.find((i) => i.id === activeTab)?.label || ''}
                </span>
              </div>
              <p className="truncate py-0.5 text-sm font-semibold leading-relaxed text-slate-900">{roleSubtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2 sm:gap-2.5">
            {user.institutionStatus && <StatusBadge status={user.institutionStatus} />}
            <ThemeSelector compact />
            <LanguageSelector compact />
            <NotificationBell />
            {!isAuthenticated && (
              <Link
                to="/login"
                className="hidden rounded-xl border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800 sm:inline-flex"
              >
                {t('nav.login')}
              </Link>
            )}
          </div>
        </header>

        <main className="flex-1 space-y-6 p-4 sm:p-6 lg:p-8">
          {!isAuthenticated && isPreviewMode && <PreviewModeBanner />}
          {children}
        </main>
      </div>
    </div>
  )
}
