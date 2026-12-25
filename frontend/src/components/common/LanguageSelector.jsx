import { useEffect, useMemo, useRef, useState } from 'react'
import { Check, ChevronDown, Globe, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { SUPPORTED_LANGUAGES, getLanguageMeta, normalizeLanguageCode } from '../../i18n/languages'
import { useAuth } from '../../context/AuthContext'

export default function LanguageSelector({ compact = false, align = 'end', className = '' }) {
  const { t, i18n } = useTranslation('common')
  const { updatePreferredLanguage } = useAuth()
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const [highlightIdx, setHighlightIdx] = useState(0)

  const containerRef = useRef(null)
  const searchInputRef = useRef(null)
  const buttonRef = useRef(null)

  const activeCode = normalizeLanguageCode(i18n.resolvedLanguage || i18n.language)
  const activeMeta = getLanguageMeta(activeCode)

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return SUPPORTED_LANGUAGES
    return SUPPORTED_LANGUAGES.filter(
      (item) =>
        item.nativeName.toLowerCase().includes(q) ||
        item.name.toLowerCase().includes(q) ||
        item.code.toLowerCase().includes(q),
    )
  }, [search])

  useEffect(() => {
    setHighlightIdx(0)
  }, [search, open])

  useEffect(() => {
    if (!open) return undefined
    const timer = setTimeout(() => searchInputRef.current?.focus(), 20)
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
      clearTimeout(timer)
      document.removeEventListener('mousedown', onOutside)
      document.removeEventListener('keydown', onEsc)
    }
  }, [open])

  const selectLanguage = async (code) => {
    setOpen(false)
    setSearch('')
    try {
      await updatePreferredLanguage(code)
    } catch {
      // UI language updated cleanly in i18next even if offline DB sync fails transiently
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
      setHighlightIdx((idx) => (filtered.length ? (idx + 1) % filtered.length : 0))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setHighlightIdx((idx) => (filtered.length ? (idx - 1 + filtered.length) % filtered.length : 0))
    } else if (e.key === 'Home') {
      e.preventDefault()
      setHighlightIdx(0)
    } else if (e.key === 'End') {
      e.preventDefault()
      setHighlightIdx(Math.max(0, filtered.length - 1))
    } else if (e.key === 'Enter' && filtered[highlightIdx]) {
      e.preventDefault()
      selectLanguage(filtered[highlightIdx].code)
    }
  }

  const dropdownAlignClass = align === 'start' ? 'start-0' : 'end-0'

  return (
    <div ref={containerRef} className={`relative inline-block ${className}`} onKeyDown={handleKeyDown}>
      <button
        ref={buttonRef}
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`${t('language.selectLanguage')}: ${activeMeta.nativeName}`}
        data-testid="language-selector-btn"
        className={`inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white font-semibold text-slate-700 shadow-xs transition hover:border-indigo-300 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-indigo-500/40 ${
          compact ? 'px-2.5 py-1.5 text-xs' : 'px-3 py-2 text-xs'
        }`}
      >
        <Globe className="h-4 w-4 shrink-0 text-indigo-600" aria-hidden="true" />
        <span className="max-w-[7.5rem] truncate">{activeMeta.nativeName}</span>
        {!compact && activeMeta.dir === 'rtl' && (
          <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-bold text-indigo-700">
            {t('language.rtlBadge')}
          </span>
        )}
        <ChevronDown
          className={`h-3.5 w-3.5 shrink-0 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
          aria-hidden="true"
        />
      </button>

      {open && (
        <div
          className={`absolute ${dropdownAlignClass} z-50 mt-2 w-72 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900`}
          data-testid="language-selector-menu"
        >
          <div className="border-b border-slate-100 p-2.5 dark:border-slate-800">
            <div className="relative">
              <Search className="pointer-events-none absolute top-2.5 start-2.5 h-3.5 w-3.5 text-slate-400" />
              <input
                ref={searchInputRef}
                type="search"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('language.searchPlaceholder')}
                aria-label={t('language.searchPlaceholder')}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 py-1.5 ps-8 pe-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder:text-slate-500 dark:focus:bg-slate-800"
              />
            </div>
          </div>

          <ul
            role="listbox"
            aria-label={t('language.selectLanguage')}
            className="max-h-72 overflow-y-auto py-1"
          >
            {filtered.length === 0 ? (
              <li className="px-3.5 py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                {t('language.noMatches')}
              </li>
            ) : (
              filtered.map((lang, idx) => {
                const isSelected = lang.code === activeCode
                const isHighlighted = idx === highlightIdx
                return (
                  <li key={lang.code} role="option" aria-selected={isSelected}>
                    <button
                      type="button"
                      onMouseEnter={() => setHighlightIdx(idx)}
                      onClick={() => selectLanguage(lang.code)}
                      data-testid={`lang-option-${lang.code}`}
                      className={`flex w-full items-center justify-between px-3.5 py-2 text-start text-xs transition ${
                        isSelected
                          ? 'bg-indigo-50 font-semibold text-indigo-900 dark:bg-indigo-950/70 dark:text-indigo-200'
                          : isHighlighted
                            ? 'bg-slate-100 text-slate-900 dark:bg-slate-800 dark:text-slate-100'
                            : 'text-slate-700 hover:bg-slate-50 dark:text-slate-200 dark:hover:bg-slate-800/60'
                      }`}
                    >
                      <span className="flex flex-col">
                        <span className="text-[13px] font-semibold leading-tight">
                          {lang.nativeName}
                        </span>
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          {lang.name} ({lang.code.toUpperCase()})
                          {lang.dir === 'rtl' ? ` • ${t('language.rtlBadge')}` : ''}
                        </span>
                      </span>
                      {isSelected && <Check className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />}
                    </button>
                  </li>
                )
              })
            )}
          </ul>
        </div>
      )}
    </div>
  )
}
