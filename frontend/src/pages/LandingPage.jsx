import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ShieldCheck,
  QrCode,
  Building2,
  FileCheck2,
  History,
  FileSpreadsheet,
  Lock,
  ArrowRight,
  CheckCircle2,
  Search,
  Layers,
  Ban,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { PREVIEW_CERTIFICATES } from '../data/previewFixtures'
import StatusBadge from '../components/common/StatusBadge'

const FEATURE_ICONS = [Building2, FileCheck2, QrCode, History, FileSpreadsheet, Ban]

export default function LandingPage() {
  const { t } = useTranslation(['public', 'common'])
  const [demoCode, setDemoCode] = useState('CC-2026-MIT-8F3A91')
  const matchedDemo =
    PREVIEW_CERTIFICATES.find((c) => c.certificateCode.toUpperCase() === demoCode.trim().toUpperCase()) || null

  const trustBullets = t('public:landing.trustBullets', { returnObjects: true }) || []
  const challenges = t('public:landing.challenges', { returnObjects: true }) || []
  const workflowSteps = t('public:landing.workflowSteps', { returnObjects: true }) || []
  const featureCards = t('public:landing.featureCards', { returnObjects: true }) || []
  const secCards = t('public:landing.secCards', { returnObjects: true }) || []
  const secIcons = [Lock, Layers, ShieldCheck]

  return (
    <div>
      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-slate-200 bg-gradient-to-b from-indigo-50/70 via-white to-slate-50 dark:border-slate-800 dark:from-[#0B1120] dark:via-[#111827] dark:to-[#0B1120]">
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-14 sm:px-6 lg:grid-cols-12 lg:px-8 lg:py-24">
          <div className="lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-indigo-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-indigo-700 shadow-xs dark:border-indigo-500/35 dark:bg-indigo-950/50 dark:text-indigo-300">
              <ShieldCheck className="h-4 w-4 shrink-0" />
              <span>{t('public:landing.badge')}</span>
            </div>

            <h1 className="cc-hero-title mt-5 font-extrabold text-slate-900 dark:text-slate-50">
              <span className="block">{t('public:landing.heroTitle')}</span>
              <span className="mt-2 block text-indigo-600 dark:text-indigo-400">
                {t('public:landing.heroHighlight')}
              </span>
            </h1>

            <p className="cc-body-text mt-5 max-w-2xl text-base leading-relaxed text-slate-600 sm:text-lg dark:text-slate-300">
              {t('public:landing.heroDesc')}
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-3.5">
              <Link
                to="/verify"
                className="cc-btn-text inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 dark:bg-indigo-500 dark:hover:bg-indigo-400"
              >
                <QrCode className="h-4 w-4" />
                {t('public:landing.verifyCta')}
                <ArrowRight className="h-4 w-4 rtl:rotate-180" />
              </Link>
              <Link
                to="/register-institution"
                className="cc-btn-text inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3.5 text-sm font-semibold text-slate-800 shadow-xs transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
              >
                <Building2 className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                {t('public:landing.onboardCta')}
              </Link>
              <Link
                to="/institutions"
                className="cc-btn-text inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3.5 text-xs font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                {t('public:landing.directoryCta')}
              </Link>
            </div>

            <div className="mt-8 grid max-w-2xl grid-cols-2 gap-3 border-t border-slate-200 pt-6 dark:border-slate-800 sm:grid-cols-4">
              {Array.isArray(trustBullets) &&
                trustBullets.map((item) => (
                  <div key={item} className="flex items-start gap-1.5 text-xs font-semibold text-slate-800 dark:text-slate-200">
                    <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                    <span>{item}</span>
                  </div>
                ))}
            </div>
          </div>

          <div className="lg:col-span-5">
            <div className="rounded-3xl border border-slate-200 bg-white p-6 shadow-xl shadow-slate-200/60 dark:border-slate-700/80 dark:bg-[#162033] dark:shadow-slate-950/60">
              <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-4 dark:border-slate-700/70">
                <div className="min-w-0">
                  <span className="cc-label-text block text-xs font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
                    {t('public:landing.demoBadge')}
                  </span>
                  <h2 className="cc-card-title text-base font-bold text-slate-900 dark:text-slate-100">
                    {t('public:landing.demoTitle')}
                  </h2>
                </div>
                <StatusBadge status="VERIFIED" />
              </div>

              <div className="mt-4 space-y-3 text-sm">
                <div className="flex justify-between gap-2 rounded-xl bg-slate-50 px-3.5 py-2.5 dark:bg-slate-800/80">
                  <span className="text-slate-500 dark:text-slate-400">{t('public:landing.snapshotLabels.certId')}</span>
                  <span className="font-mono font-semibold text-slate-900 dark:text-slate-100" data-ltr="true">CC-2026-MIT-8F3A91</span>
                </div>
                <div className="flex justify-between gap-2 rounded-xl bg-slate-50 px-3.5 py-2.5 dark:bg-slate-800/80">
                  <span className="text-slate-500 dark:text-slate-400">{t('public:landing.snapshotLabels.maskedHolder')}</span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">A***** S*****</span>
                </div>
                <div className="flex justify-between gap-2 rounded-xl bg-slate-50 px-3.5 py-2.5 dark:bg-slate-800/80">
                  <span className="text-slate-500 dark:text-slate-400">{t('public:landing.snapshotLabels.program')}</span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">B.Tech CSE</span>
                </div>
                <div className="flex justify-between gap-2 rounded-xl bg-slate-50 px-3.5 py-2.5 dark:bg-slate-800/80">
                  <span className="text-slate-500 dark:text-slate-400">{t('public:landing.snapshotLabels.institution')}</span>
                  <span className="font-semibold text-slate-900 dark:text-slate-100">Metropolitan Inst. of Tech</span>
                </div>
                <div className="flex justify-between gap-2 rounded-xl bg-slate-50 px-3.5 py-2.5 dark:bg-slate-800/80">
                  <span className="text-slate-500 dark:text-slate-400">{t('public:landing.snapshotLabels.origin')}</span>
                  <StatusBadge status="BLOCKCHAIN_ISSUED" />
                </div>
              </div>

              <div className="mt-5 flex items-center justify-between gap-2 rounded-xl bg-indigo-50 px-4 py-3 text-xs text-indigo-900 dark:bg-indigo-950/60 dark:text-indigo-200">
                <span>{t('common:preview.badge')}</span>
                <Link to="/verify/CC-2026-MIT-8F3A91" className="shrink-0 font-semibold underline">
                  {t('common:nav.verify')} &rarr;
                </Link>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Challenge Introduction */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="grid gap-10 rounded-3xl border border-slate-200 bg-white p-8 shadow-xs lg:grid-cols-2 lg:p-12">
          <div>
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              {t('public:landing.challengeTag')}
            </span>
            <h2 className="cc-section-title mt-2 font-bold text-slate-900 dark:text-slate-50">
              {t('public:landing.challengeTitle')}
            </h2>
            <p className="cc-body-text mt-4 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
              {t('public:landing.challengeDesc')}
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-1">
            {Array.isArray(challenges) &&
              challenges.map((item) => (
                <div key={item.title} className="rounded-2xl bg-slate-50 p-4">
                  <h3 className="text-sm font-bold text-slate-900">{item.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-600">{item.desc}</p>
                </div>
              ))}
          </div>
        </div>
      </section>

      {/* How CertiChain Works */}
      <section id="how-it-works" className="border-y border-slate-200 bg-white py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
              {t('public:landing.workflowTag')}
            </span>
            <h2 className="cc-section-title mt-2 font-bold text-slate-900 dark:text-slate-50">
              {t('public:landing.workflowTitle')}
            </h2>
            <p className="mt-2 text-sm text-slate-600">{t('public:landing.workflowDesc')}</p>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-4">
            {Array.isArray(workflowSteps) &&
              workflowSteps.map((item) => (
                <div key={item.step} className="rounded-2xl border border-slate-200 bg-slate-50/70 p-6">
                  <span className="font-mono text-xs font-bold text-indigo-600">{item.step}</span>
                  <h3 className="mt-2 text-base font-bold text-slate-900">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600">{item.desc}</p>
                </div>
              ))}
          </div>
        </div>
      </section>

      {/* Main Features */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600">
            {t('public:landing.featuresTag')}
          </span>
          <h2 className="cc-section-title mt-2 font-bold text-slate-900 dark:text-slate-50">
            {t('public:landing.featuresTitle')}
          </h2>
          <p className="mt-2 text-sm text-slate-600">{t('public:landing.featuresDesc')}</p>
        </div>

        <div className="mt-10 grid gap-6 md:grid-cols-2 lg:grid-cols-3">
          {Array.isArray(featureCards) &&
            featureCards.map((feat, idx) => {
              const Icon = FEATURE_ICONS[idx % FEATURE_ICONS.length]
              return (
                <div key={feat.title} className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="mt-4 text-base font-bold text-slate-900">{feat.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-600">{feat.desc}</p>
                </div>
              )
            })}
        </div>
      </section>

      {/* Interactive Demonstration */}
      <section className="border-y border-slate-200 bg-slate-900 py-16 text-white dark:border-slate-800 dark:bg-[#111827]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="grid gap-10 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-5">
              <span className="text-xs font-semibold uppercase tracking-wider text-indigo-400">
                {t('public:landing.demoBadge')}
              </span>
              <h2 className="cc-section-title mt-2 font-bold text-white">{t('public:landing.demoTitle')}</h2>
              <p className="mt-3 text-sm leading-relaxed text-slate-300">
                {t('common:preview.notice')}
              </p>
              <div className="mt-5 flex flex-wrap gap-2">
                {PREVIEW_CERTIFICATES.map((cert) => (
                  <button
                    key={cert.id}
                    type="button"
                    onClick={() => setDemoCode(cert.certificateCode)}
                    className={`rounded-lg px-2.5 py-1.5 font-mono text-xs transition ${
                      demoCode === cert.certificateCode
                        ? 'bg-indigo-500 text-white'
                        : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                    }`}
                  >
                    {cert.certificateCode}
                  </button>
                ))}
              </div>
            </div>

            <div className="lg:col-span-7">
              <div className="rounded-2xl border border-slate-700 bg-slate-800/90 p-6">
                <div className="flex flex-col gap-3 sm:flex-row">
                  <div className="relative flex-1">
                    <Search className="absolute top-3 start-3.5 h-4 w-4 text-slate-400" />
                    <input
                      type="text"
                      value={demoCode}
                      onChange={(e) => setDemoCode(e.target.value)}
                      className="w-full rounded-xl border border-slate-600 bg-slate-900 py-2.5 pe-4 ps-10 font-mono text-sm text-white outline-none focus:border-indigo-400"
                    />
                  </div>
                  <Link
                    to={`/verify/${encodeURIComponent(demoCode.trim() || 'CC-2026-MIT-8F3A91')}`}
                    className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-500"
                  >
                    {t('common:nav.verify')}
                    <ArrowRight className="h-4 w-4 rtl:rotate-180" />
                  </Link>
                </div>

                {matchedDemo ? (
                  <div className="mt-5 rounded-xl border border-slate-700 bg-slate-900/90 p-4 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-indigo-300">{matchedDemo.certificateCode}</span>
                      <div className="flex items-center gap-2">
                        <StatusBadge status={matchedDemo.verificationStatus} />
                        <StatusBadge status={matchedDemo.credentialOrigin} />
                      </div>
                    </div>
                    <div className="mt-3 grid gap-2 text-xs text-slate-300 sm:grid-cols-2">
                      <p>{matchedDemo.maskedStudentName}</p>
                      <p>{matchedDemo.degreeOrCourse}</p>
                      <p>{matchedDemo.institutionName}</p>
                      <p data-ltr="true">{matchedDemo.issueDate}</p>
                    </div>
                  </div>
                ) : (
                  <div className="mt-5 rounded-xl border border-slate-700 bg-slate-900/90 p-4 text-xs text-slate-300">
                    <StatusBadge status="CERTIFICATE_NOT_FOUND" /> <span className="font-mono">{demoCode}</span>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Institutional Onboarding */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="grid gap-10 rounded-3xl border border-indigo-100 bg-indigo-50/60 p-8 dark:border-indigo-500/25 dark:bg-indigo-950/35 lg:grid-cols-12 lg:items-center lg:p-12">
          <div className="lg:col-span-8">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-700 dark:text-indigo-400">
              {t('public:landing.ctaTag')}
            </span>
            <h2 className="cc-section-title mt-2 font-bold text-slate-900 dark:text-slate-50">
              {t('public:landing.ctaTitle')}
            </h2>
            <p className="cc-body-text mt-3 text-sm leading-relaxed text-slate-600 dark:text-slate-300">{t('public:landing.ctaDesc')}</p>
          </div>
          <div className="flex flex-col gap-3 lg:col-span-4">
            <Link
              to="/register-institution"
              className="cc-btn-text inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-6 py-3.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 dark:bg-indigo-500 dark:hover:bg-indigo-400"
            >
              {t('public:landing.ctaBtn')}
              <ArrowRight className="h-4 w-4 rtl:rotate-180" />
            </Link>
            <Link
              to="/verify"
              className="cc-btn-text inline-flex items-center justify-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3 text-sm font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {t('public:landing.ctaSubBtn')}
            </Link>
          </div>
        </div>
      </section>

      {/* Security Section */}
      <section id="security" className="border-t border-slate-200 bg-white py-16 dark:border-slate-800 dark:bg-[#0B1120]">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="max-w-2xl">
            <span className="text-xs font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
              {t('public:landing.secTag')}
            </span>
            <h2 className="cc-section-title mt-2 font-bold text-slate-900 dark:text-slate-50">
              {t('public:landing.secTitle')}
            </h2>
            <p className="cc-body-text mt-2 text-sm text-slate-600 dark:text-slate-300">{t('public:landing.secDesc')}</p>
          </div>

          <div className="mt-10 grid gap-6 md:grid-cols-3">
            {Array.isArray(secCards) &&
              secCards.map((card, idx) => {
                const Icon = secIcons[idx % secIcons.length]
                return (
                  <div key={card.title} className="rounded-2xl border border-slate-200 p-6 dark:border-slate-700/80 dark:bg-[#162033]">
                    <Icon className="h-6 w-6 text-indigo-600 dark:text-indigo-400" />
                    <h3 className="cc-card-title mt-4 text-base font-bold text-slate-900 dark:text-slate-100">{card.title}</h3>
                    <p className="cc-body-text mt-2 text-sm text-slate-600 dark:text-slate-300">{card.desc}</p>
                  </div>
                )
              })}
          </div>
        </div>
      </section>
    </div>
  )
}
