import { useEffect, useRef, useState } from 'react'
import { Check, ChevronDown, Monitor, Moon, Sun } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useTheme } from '../../context/ThemeContext'

const THEME_OPTIONS = [
  { id: 'light', Icon: Sun, labelKey: 'theme.light' },
  { id: 'dark', Icon: Moon, labelKey: 'theme.dark' },
  { id: 'system', Icon: Monitor, labelKey: 'theme.system' },
]

export default function ThemeSelector({ compact = false, align = 'end', className = '' }) {
  const { t } = useTranslation('common')
  const { themeMode, resolvedTheme, setThemeMode } = useTheme()
  const [open, setOpen] = useState(false)
  const [highlightIdx, setHighlightIdx] = useState(() =>
    Math.max(
      0,
      THEME_OPTIONS.findIndex((opt) => opt.id === themeMode),
    ),
  )

  const containerRef = useRef(null)
  const buttonRef = useRef(null)

  const activeOpt = THEME_OPTIONS.find((opt) => opt.id === themeMode) || THEME_OPTIONS[2]
  const ActiveIcon = activeOpt.Icon

  useEffect(() => {
    const idx = THEME_OPTIONS.findIndex((opt) => opt.id === themeMode)
    if (idx >= 0) setHighlightIdx(idx)
  }, [themeMode])

  useEffect(() => {
    if (!open) return undefined
    const onOutside = (e) => {
      if (containerRef.current && !containerRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    const onEsc = (e) => {
      if (e.key === 'Escape') {
        setOpen(false)
        buttonRef.current?.focus()
      }
    }
    document.addEventListener('mousedown', onOutside)
    document.addEventListener('keydown', onEsc)
    return () => {
      document.removeEventListener('mousedown', onOutside)
      document.removeEventListener('keydown', onEsc)
    }
  }, [open])

  const selectTheme = async (mode) => {
    setOpen(false)
    try {
      await setThemeMode(mode)
    } catch {
      // Visual state already switched immediately and stored in localStorage
    }
  }

  const handleKeyDown = (e) => {
    if (!open) {
      if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
        e.preventDefault()
        setOpen(true)
      }
      return
    }
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setHighlightIdx((idx) => (idx + 1) % THEME_OPTIONS.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlightIdx((idx) => (idx - 1 + THEME_OPTIONS.length) % THEME_OPTIONS.length)
    } else if (e.key === 'Home') {
      e.preventDefault()
      setHighlightIdx(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      setHighlightIdx(THEME_OPTIONS.length - 1)
    } else if (e.key === 'Enter' && THEME_OPTIONS[highlightIdx]) {
      e.preventDefault()
      selectTheme(THEME_OPTIONS[highlightIdx].id)
    }
  }

  const dropdownAlignClass = align === 'start' ? 'start-0' : 'end-0'
  const currentTitle =
    themeMode === 'system'
      ? `${t('theme.label')}: ${t('theme.system')} (${resolvedTheme === 'dark' ? t('theme.dark') : t('theme.light')})`
      : `${t('theme.label')}: ${t(activeOpt.labelKey)}`

  return (
    <div ref={containerRef} className={`relative inline-block ${className}`} onKeyDown={handleKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={currentTitle}
        title={currentTitle}
        data-testid="theme-selector-btn"
        className={`inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white font-semibold text-slate-700 shadow-xs transition hover:border-indigo-300 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500/40 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-indigo-400 dark:hover:bg-slate-700 ${
          compact ? 'px-2.5 py-1.5 text-xs' : 'px-3 py-2 text-xs'
        }`}
      >
        <ActiveIcon
          className={`h-4 w-4 shrink-0 ${
            themeMode === 'dark'
              ? 'text-indigo-500 dark:text-indigo-400'
              : themeMode === 'light'
                ? 'text-amber-500 dark:text-amber-400'
                : 'text-slate-600 dark:text-slate-300'
          }`}
          aria-hidden="true"
        />
        {!compact && <span className="whitespace-nowrap">{t(activeOpt.labelKey)}</span>}
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <div
          className={`absolute ${dropdownAlignClass} z-50 mt-2 w-52 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900`}
          data-testid="theme-selector-menu"
        >
          <div className="border-b border-slate-100 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:text-slate-400">
            {t('theme.label')}
          </div>
          <ul role="listbox" aria-label={t('theme.label')} className="py-1">
            {THEME_OPTIONS.map((opt, idx) => {
              const Icon = opt.Icon
              const isSelected = opt.id === themeMode
              const isHighlighted = idx === highlightIdx
              return (
                <li
                  key={opt.id}
                  role="option"
                  aria-selected={isSelected}
                  data-theme-option={opt.id}
                  onMouseEnter={() => setHighlightIdx(idx)}
                  onClick={() => selectTheme(opt.id)}
                  className={`flex cursor-pointer items-center justify-between gap-2 px-3.5 py-2.5 text-xs transition ${
                    isSelected
                      ? 'bg-indigo-50 text-indigo-900 dark:bg-indigo-950/70 dark:text-indigo-200'
                      : isHighlighted
                        ? 'bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-slate-100'
                        : 'text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800/60'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <Icon className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
                    <div className="min-w-0">
                      <span className="block font-semibold">{t(opt.labelKey)}</span>
                      {opt.id === 'system' && (
                        <span className="block text-[10px] text-slate-500 dark:text-slate-400">
                          {resolvedTheme === 'dark' ? t('theme.systemResolvedDark') : t('theme.systemResolvedLight')}
                        </span>
                      )}
                    </div>
                  </div>
                  {isSelected && (
                    <Check className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" aria-hidden="true" />
                  )}
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}
