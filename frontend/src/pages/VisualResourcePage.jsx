import { useEffect, useState } from 'react'
import { SectionRefreshControl } from '../components/common/SectionRefreshControl'
import { CheckIcon, CloseIcon, CopyIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'

const ARCH_LABELS = {
  split_editorial: 'Split Editorial',
  minimal_clean: 'Minimal Modern',
  bento_mosaic: 'Bento Mosaic',
  asymmetric_bold: 'Asymmetric Bold',
  immersive_dark: 'Immersive Dark',
  sidebar_rail: 'Sidebar Hub',
  magazine_masthead: 'Editorial Grid',
  action_widget: 'Booking Flow',
  panorama_gallery: 'Panorama Gallery',
  monogram_tiers: 'Tier Matrix',
  catalog_filter_grid: 'Catalog & Filters',
  product_detail: 'Product Detail',
  analytics_dashboard: 'Analytics Hub',
  mobile_app_frames: 'Mobile Screens',
  brand_moodboard: 'Brand System',
}

function formatArchitectureLabel(arch) {
  const key = String(arch || '').trim().toLowerCase()
  if (!key) return 'Concept'
  if (ARCH_LABELS[key]) return ARCH_LABELS[key]
  return key
    .split('_')
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

export function WebsiteMockupPreview({ item }) {
  const palette = item?.colorPalette || {}
  const spec = item?.previewSpec || {}
  const typo = item?.typography || {}

  const primary = palette.primary_hex || '#6D1F35'
  const secondary = palette.secondary_hex || '#F4EDE6'
  const accent = palette.accent_hex || '#B84A62'
  const bg = palette.background_hex || '#FCF9F6'
  const ink = palette.text_hex || '#1C1917'

  const navLinks =
    Array.isArray(spec.navLinks) && spec.navLinks.length > 0
      ? spec.navLinks.slice(0, 4)
      : (item.layoutBlueprint || ['Overview', 'Features', 'Explore', 'Contact']).slice(0, 4)

  const cards =
    Array.isArray(spec.cards) && spec.cards.length > 0
      ? spec.cards.slice(0, 3)
      : [
          { title: 'Core Module', subtitle: 'Tailored to project goals', badge: 'Core' },
          { title: 'Key Capability', subtitle: 'Structured client flow', badge: 'Included' },
          { title: 'Conversion Step', subtitle: 'Direct call to action', badge: 'Action' },
        ]

  const heroTitle = spec.heroHeadline || spec.headline || item.title || 'Project Showcase'
  const heroSubtitle =
    spec.heroSubcopy ||
    spec.subline ||
    item.whyItSuits ||
    item.description ||
    'Structured modern web interface.'
  const ctaText = spec.primaryCta || spec.ctaLabel || 'Get Started'
  const secondaryCta = spec.secondaryCta || 'Learn More'
  const domainHint = spec.domainHint || item.layoutArchitecture || 'Responsive Layout'
  const arch = (item.layoutArchitecture || spec.layoutArchitecture || spec.heroLayout || '').toLowerCase()
  const isDarkHero = bg.toLowerCase().startsWith('#0') || bg.toLowerCase().startsWith('#11') || arch.includes('dark')
  const isSidebar = arch.includes('sidebar') || arch === 'analytics_dashboard'

  const headingStyle = typo.heading_font ? { fontFamily: `'${typo.heading_font}', serif` } : undefined
  const bodyStyle = typo.body_font ? { fontFamily: `'${typo.body_font}', sans-serif` } : undefined

  if (arch === 'mobile_app_frames') {
    return (
      <div
        className="mx-auto w-full overflow-hidden rounded-xl border border-line-strong p-5 shadow-sm"
        style={{ backgroundColor: secondary, color: ink, ...bodyStyle }}
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <span className="text-[10px] font-semibold tracking-wider uppercase" style={{ color: accent }}>
              {item.designCategory || 'Mobile Experience'}
            </span>
            <h4 className="text-base font-semibold" style={headingStyle}>
              {item.title || 'Mobile App Flow'} — 3-Screen Suite
            </h4>
          </div>
          <span className="rounded-full border px-2.5 py-0.5 text-[10px] font-medium" style={{ borderColor: `${ink}20`, backgroundColor: bg }}>
            iOS &amp; Android Responsive
          </span>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          {[
            { tag: '01 · Onboarding', heading: heroTitle, sub: heroSubtitle, action: ctaText, featured: false },
            { tag: '02 · Main Feed', heading: cards[0]?.title || 'Overview', sub: cards[0]?.subtitle || '', action: navLinks[0] || 'Explore', featured: true },
            { tag: '03 · Detail Flow', heading: cards[1]?.title || 'Details', sub: cards[1]?.subtitle || '', action: secondaryCta, featured: false },
          ].map((screen, sIdx) => (
            <div
              key={screen.tag}
              className="flex flex-col justify-between rounded-[24px] border-4 p-3.5 shadow-sm"
              style={{
                borderColor: ink,
                backgroundColor: bg,
                transform: screen.featured ? 'translateY(-4px)' : undefined,
              }}
            >
              <div>
                <div className="mx-auto mb-3 h-2 w-12 rounded-full opacity-80" style={{ backgroundColor: ink }} />
                <span className="text-[9px] font-semibold tracking-wider uppercase" style={{ color: accent }}>
                  {screen.tag}
                </span>
                <div
                  className="mt-2 rounded-xl p-3"
                  style={{ backgroundColor: sIdx === 1 ? primary : secondary, color: sIdx === 1 ? '#FFFFFF' : ink }}
                >
                  <div className="text-xs font-semibold leading-snug" style={headingStyle}>
                    {screen.heading}
                  </div>
                  <p className="mt-1 line-clamp-2 text-[10px] opacity-85">{screen.sub}</p>
                </div>
                <div className="mt-2.5 space-y-1.5">
                  {cards.slice(0, 2).map((c, idx) => (
                    <div
                      key={`${sIdx}-${idx}`}
                      className="rounded-lg border px-2.5 py-1.5 text-[10px]"
                      style={{ borderColor: `${ink}18`, backgroundColor: secondary }}
                    >
                      <div className="font-semibold">{c.title}</div>
                    </div>
                  ))}
                </div>
              </div>
              <div className="mt-3">
                <div
                  className="rounded-full py-1.5 text-center text-[10px] font-semibold text-white"
                  style={{ backgroundColor: sIdx === 2 ? accent : primary }}
                >
                  {screen.action}
                </div>
              </div>
            </div>
          ))}
        </div>
      </div>
    )
  }

  if (arch === 'brand_moodboard') {
    const tokens = [
      { label: 'Primary', hex: primary },
      { label: 'Accent', hex: accent },
      { label: 'Surface', hex: secondary },
      { label: 'Canvas', hex: bg },
      { label: 'Ink', hex: ink },
    ]
    return (
      <div
        className="mx-auto w-full overflow-hidden rounded-xl border border-line-strong p-5 shadow-sm"
        style={{ backgroundColor: bg, color: ink, ...bodyStyle }}
      >
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b pb-3" style={{ borderColor: `${ink}16` }}>
          <div>
            <span className="text-[10px] font-semibold tracking-wider uppercase" style={{ color: accent }}>
              Visual Brand Direction
            </span>
            <h4 className="text-lg font-semibold" style={headingStyle}>
              {item.title} — {item.designCategory || 'Brand System'}
            </h4>
          </div>
          <span className="rounded-full px-3 py-1 text-[10px] font-medium" style={{ backgroundColor: secondary }}>
            {typo.heading_font || 'Display'} + {typo.body_font || 'Sans'}
          </span>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border p-4" style={{ backgroundColor: secondary, borderColor: `${ink}14` }}>
            <div className="text-[10px] font-semibold uppercase" style={{ color: accent }}>
              Typography Specimen
            </div>
            <div className="mt-2 text-5xl font-bold tracking-tight" style={{ color: primary, ...headingStyle }}>
              Aa Bb
            </div>
            <div className="mt-3 text-sm font-semibold" style={headingStyle}>{heroTitle}</div>
            <p className="mt-1 text-[11px] opacity-80">{heroSubtitle}</p>
          </div>
          <div className="rounded-xl border p-4" style={{ borderColor: `${ink}14` }}>
            <div className="text-[10px] font-semibold uppercase" style={{ color: accent }}>
              Palette Tokens
            </div>
            <div className="mt-3 grid grid-cols-5 gap-2">
              {tokens.map((t) => (
                <div key={t.label} className="text-center">
                  <div
                    className="h-16 w-full rounded-lg border"
                    style={{ backgroundColor: t.hex, borderColor: `${ink}18` }}
                  />
                  <div className="mt-1 text-[9px] font-bold">{t.hex}</div>
                  <div className="text-[9px] opacity-70">{t.label}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-4">
          {navLinks.map((section, idx) => (
            <div
              key={`${section}-${idx}`}
              className="rounded-lg border px-3 py-2 text-[11px] font-semibold"
              style={{
                backgroundColor: idx === 0 ? primary : secondary,
                color: idx === 0 ? '#FFFFFF' : ink,
                borderColor: `${ink}15`,
              }}
            >
              0{idx + 1} · {section}
            </div>
          ))}
        </div>
      </div>
    )
  }

  return (
    <div
      className="mx-auto w-full overflow-hidden rounded-xl border border-line-strong shadow-sm"
      style={{ backgroundColor: bg, color: ink, ...bodyStyle }}
    >
      {/* Browser chrome */}
      <div
        className="flex items-center justify-between border-b px-3.5 py-2 text-[11px]"
        style={{
          backgroundColor: secondary,
          borderColor: `${ink}1a`,
          color: ink,
        }}
      >
        <div className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400/80" />
          <span className="ml-2 rounded-full bg-black/5 px-2.5 py-0.5 text-[10px] opacity-80">
            {domainHint}
          </span>
        </div>
        <span className="text-[10px] opacity-70">
          {typo.heading_font || 'Serif'} + {typo.body_font || 'Sans'}
        </span>
      </div>

      <div className={isSidebar ? 'grid md:grid-cols-[180px_1fr]' : ''}>
        {isSidebar ? (
          <aside
            className="flex flex-col justify-between border-r p-4 text-xs"
            style={{ backgroundColor: arch === 'analytics_dashboard' ? primary : secondary, color: arch === 'analytics_dashboard' ? '#FFFFFF' : ink, borderColor: `${ink}14` }}
          >
            <div>
              <div className="text-sm font-semibold" style={{ color: arch === 'analytics_dashboard' ? '#FFFFFF' : primary, ...headingStyle }}>
                {item.title || 'Workspace'}
              </div>
              <nav className="mt-4 space-y-2 opacity-90">
                {navLinks.map((link, nIdx) => (
                  <div
                    key={link}
                    className="rounded-md px-2 py-1 text-[11px]"
                    style={{ backgroundColor: nIdx === 0 ? accent : `${ink}12`, color: nIdx === 0 ? '#FFFFFF' : undefined }}
                  >
                    {link}
                  </div>
                ))}
              </nav>
            </div>
            <div
              className="mt-4 rounded-lg px-2.5 py-1.5 text-center text-[11px] font-medium text-white"
              style={{ backgroundColor: accent }}
            >
              {ctaText}
            </div>
          </aside>
        ) : null}

        <div className="p-4 sm:p-5">
          {!isSidebar && (
            <header
              className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b pb-3"
              style={{ borderColor: `${ink}14` }}
            >
              <span className="text-sm font-semibold" style={{ color: isDarkHero ? accent : primary, ...headingStyle }}>
                {item.title || 'Brand'}
              </span>
              <div className="hidden flex-wrap items-center gap-3 text-[11px] opacity-80 sm:flex">
                {navLinks.map((link) => (
                  <span key={link}>{link}</span>
                ))}
              </div>
              <span
                className="rounded-full px-3 py-1 text-[11px] font-medium text-white"
                style={{ backgroundColor: primary }}
              >
                {ctaText}
              </span>
            </header>
          )}

          {arch === 'catalog_filter_grid' ? (
            <div className="grid gap-4 sm:grid-cols-[150px_1fr]">
              <div className="rounded-xl border p-3 text-[11px]" style={{ backgroundColor: secondary, borderColor: `${ink}15` }}>
                <div className="font-semibold">Filters</div>
                <div className="mt-2 space-y-1.5 opacity-85">
                  {navLinks.map((f, fIdx) => (
                    <div key={f} className="flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-xs" style={{ backgroundColor: fIdx === 0 ? accent : `${ink}25` }} />
                      <span>{f}</span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                {cards.map((c, cIdx) => (
                  <div key={`${c.title}-${cIdx}`} className="rounded-xl border p-3" style={{ backgroundColor: bg, borderColor: `${ink}16` }}>
                    <div className="h-14 rounded-lg" style={{ backgroundColor: secondary }} />
                    <div className="mt-2 text-xs font-semibold" style={headingStyle}>{c.title}</div>
                    <p className="mt-0.5 text-[10px] opacity-75">{c.subtitle}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : arch === 'product_detail' ? (
            <div className="grid gap-4 rounded-xl border p-4 sm:grid-cols-2" style={{ backgroundColor: secondary, borderColor: `${ink}18` }}>
              <div className="space-y-2">
                <div className="aspect-[4/3] rounded-lg border p-4" style={{ backgroundColor: bg, borderColor: `${ink}15` }}>
                  <div className="text-[10px] font-semibold uppercase" style={{ color: accent }}>Featured View</div>
                  <div className="mt-4 text-sm font-semibold" style={headingStyle}>{cards[0]?.title}</div>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {[0, 1, 2].map((t) => (
                    <div key={t} className="h-9 rounded-md border" style={{ backgroundColor: bg, borderColor: t === 0 ? primary : `${ink}18` }} />
                  ))}
                </div>
              </div>
              <div className="flex flex-col justify-between space-y-3">
                <div>
                  <span className="text-[10px] font-semibold uppercase" style={{ color: accent }}>{cards[0]?.badge || 'Detail'}</span>
                  <h4 className="mt-1 text-base font-semibold" style={headingStyle}>{heroTitle}</h4>
                  <p className="mt-1 text-[11px] opacity-80">{heroSubtitle}</p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {cards.map((opt, oIdx) => (
                      <span
                        key={opt.title}
                        className="rounded-md border px-2 py-1 text-[10px] font-medium"
                        style={{
                          backgroundColor: oIdx === 0 ? primary : bg,
                          color: oIdx === 0 ? '#FFFFFF' : ink,
                          borderColor: `${ink}20`,
                        }}
                      >
                        {opt.title}
                      </span>
                    ))}
                  </div>
                </div>
                <span className="rounded-full py-2 text-center text-xs font-semibold text-white" style={{ backgroundColor: primary }}>
                  {ctaText}
                </span>
              </div>
            </div>
          ) : (
            <>
              {/* Hero */}
              <div
                className="grid gap-4 rounded-xl border p-4 sm:grid-cols-[1.25fr_0.95fr] sm:items-center sm:p-5"
                style={{
                  backgroundColor: secondary,
                  borderColor: `${ink}18`,
                }}
              >
                <div className="space-y-2.5">
                  <span
                    className="inline-block rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider"
                    style={{ backgroundColor: `${accent}24`, color: isDarkHero ? accent : primary }}
                  >
                    {item.designCategory || item.visualStyleSummary || 'Web Experience'}
                  </span>
                  <h4
                    className="text-lg font-semibold leading-snug sm:text-xl"
                    style={{ color: ink, ...headingStyle }}
                  >
                    {heroTitle}
                  </h4>
                  <p className="text-xs leading-relaxed opacity-80">{heroSubtitle}</p>
                  <div className="flex flex-wrap gap-2 pt-1">
                    <span
                      className="rounded-full px-3.5 py-1.5 text-[11px] font-medium text-white"
                      style={{ backgroundColor: primary }}
                    >
                      {ctaText}
                    </span>
                    <span
                      className="rounded-full border px-3.5 py-1.5 text-[11px] font-medium"
                      style={{ borderColor: `${ink}26`, color: ink }}
                    >
                      {secondaryCta}
                    </span>
                  </div>
                </div>

                <div
                  className="flex aspect-[4/3] flex-col justify-between rounded-lg border p-3.5"
                  style={{
                    backgroundColor: bg,
                    borderColor: `${accent}44`,
                  }}
                >
                  <div className="flex items-center justify-between text-[10px] opacity-75">
                    <span>{arch === 'analytics_dashboard' ? 'Live Telemetry' : 'Featured View'}</span>
                    <span style={{ color: accent }}>● Live Layout</span>
                  </div>
                  <div className="space-y-1.5">
                    <div className="h-2.5 w-3/4 rounded" style={{ backgroundColor: `${primary}35` }} />
                    <div className="h-2 w-1/2 rounded" style={{ backgroundColor: `${ink}20` }} />
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div
                      className="rounded-md p-2 text-[10px] font-medium"
                      style={{ backgroundColor: `${primary}16`, color: isDarkHero ? '#FFFFFF' : primary }}
                    >
                      {navLinks[0] || 'Highlights'}
                    </div>
                    <div
                      className="rounded-md p-2 text-[10px] font-medium"
                      style={{ backgroundColor: `${accent}22`, color: ink }}
                    >
                      {navLinks[1] || 'Details'}
                    </div>
                  </div>
                </div>
              </div>

              {/* Feature / Section cards */}
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                {cards.map((card, cIdx) => (
                  <div
                    key={`${card.title}-${cIdx}`}
                    className="rounded-lg border p-3"
                    style={{
                      backgroundColor: bg,
                      borderColor: `${ink}18`,
                    }}
                  >
                    <span
                      className="inline-block rounded px-1.5 py-0.5 text-[9px] font-semibold uppercase"
                      style={{ backgroundColor: `${accent}22`, color: isDarkHero ? accent : primary }}
                    >
                      {card.badge || `Section ${cIdx + 1}`}
                    </span>
                    <div className="mt-1.5 text-xs font-semibold" style={headingStyle}>
                      {card.title}
                    </div>
                    <p className="mt-0.5 text-[11px] opacity-75">{card.subtitle}</p>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  )
}

export function VisualResourcePage({
  project,
  jobProgress = null,
  isReanalyzingProject = false,
  refreshingSections = {},
  sectionErrors = {},
  onRefreshSection,
  onShowMoreDesigns,
  onRetryDesignImage,
  onDesignConceptAction,
  onExportConcept,
  onPrevious,
  onNext,
  onGoToDashboard,
}) {
  const [copiedKey, setCopiedKey] = useState(null)
  const [previewItemId, setPreviewItemId] = useState(null)
  const [previewMode, setPreviewMode] = useState('image')
  const [isLoadingMore, setIsLoadingMore] = useState(false)
  const [retryingId, setRetryingId] = useState(null)
  const [retryBustById, setRetryBustById] = useState({})
  const [failedImageUrls, setFailedImageUrls] = useState({})
  const [actionBusyId, setActionBusyId] = useState(null)
  const [actionError, setActionError] = useState('')
  const [isEditingModal, setIsEditingModal] = useState(false)
  const [editName, setEditName] = useState('')
  const [editNotes, setEditNotes] = useState('')
  const [isExportingId, setIsExportingId] = useState(null)

  const visualResources = project?.visualResources || {}
  const visualSuggestions = visualResources.visualSuggestions || []
  const moodboards = visualResources.moodboards || []
  const referenceImages = visualResources.referenceImages || []
  const designRecommendations = visualResources.designRecommendations || []
  const colorPaletteTokens = visualResources.colorPaletteTokens || []
  const typographySpec = visualResources.typographySpec || null
  const layoutStructure = visualResources.layoutStructure || []
  const uiComponents = visualResources.uiComponents || []
  const allVisualItems = [...moodboards, ...referenceImages]

  const previewItem = previewItemId
    ? allVisualItems.find(
        (item) => (item.conceptId || item.id) === previewItemId
      ) || null
    : null

  useEffect(() => {
    if (!previewItem) return
    function handleKeyDown(event) {
      if (event.key === 'Escape') {
        setPreviewItemId(null)
        setIsEditingModal(false)
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [previewItem])

  const openPreview = (item) => {
    const id = item.conceptId || item.id
    setPreviewItemId(id)
    setPreviewMode(item?.imageUrl ? 'image' : 'mockup')
    setEditName(item.title || '')
    setEditNotes(item.rawNotes || item.prompt || '')
    setIsEditingModal(false)
    setActionError('')
  }

  const handleCopy = async (key, value) => {
    try {
      await navigator.clipboard?.writeText(value)
    } catch {
      // Clipboard fallback ignored if restricted
    }
    setCopiedKey(key)
    window.setTimeout(() => {
      setCopiedKey((prev) => (prev === key ? null : prev))
    }, 1600)
  }

  const handleShowMore = async () => {
    if (!onShowMoreDesigns || !project) return
    setActionError('')
    setIsLoadingMore(true)
    try {
      await onShowMoreDesigns(project, 5)
    } catch (err) {
      setActionError(err?.message || 'Unable to generate more design concepts.')
    } finally {
      setIsLoadingMore(false)
    }
  }

  const handleRetryImage = async (conceptId) => {
    if (!onRetryDesignImage || !project || !conceptId) return
    setActionError('')
    setRetryingId(conceptId)
    try {
      const updated = await onRetryDesignImage(project, conceptId)
      const retriedCard = (updated?.visualResources?.moodboards || []).find(
        (m) => (m.conceptId || m.id) === conceptId
      )
      setFailedImageUrls((prev) => {
        const next = { ...prev }
        if (retriedCard?.imageUrl) delete next[retriedCard.imageUrl]
        if (retriedCard?.thumbnailUrl) delete next[retriedCard.thumbnailUrl]
        return next
      })
      setRetryBustById((prev) => ({ ...prev, [conceptId]: Date.now() }))
    } catch (err) {
      setActionError(err?.message || 'Unable to retry image generation right now.')
    } finally {
      setRetryingId(null)
    }
  }

  const runConceptAction = async (conceptId, payload) => {
    if (!onDesignConceptAction || !project) return
    setActionError('')
    setActionBusyId(conceptId)
    try {
      await onDesignConceptAction(project, {
        concept_id: conceptId,
        ...payload,
      })
      if (payload?.action === 'edit' || payload?.action === 'reset') {
        setRetryBustById((prev) => ({ ...prev, [conceptId]: Date.now() }))
      }
    } catch (err) {
      setActionError(err?.message || 'Unable to update design concept.')
    } finally {
      setActionBusyId(null)
    }
  }

  const handleSaveModalEdit = async (event) => {
    event.preventDefault()
    if (!previewItem) return
    const conceptId = previewItem.conceptId || previewItem.id
    await runConceptAction(conceptId, {
      action: 'edit',
      name: editName.trim() || previewItem.title,
      prompt_or_template_notes: editNotes.trim() || previewItem.rawNotes,
    })
    setIsEditingModal(false)
  }

  const handleExportConcept = async (item) => {
    if (!onExportConcept || !project) return
    const conceptId = item.conceptId || item.id
    setActionError('')
    setIsExportingId(conceptId)
    try {
      const bundle = await onExportConcept(project.projectId, conceptId)
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: 'application/json',
      })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      const safeName = (item.title || conceptId)
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, '-')
        .replace(/^-|-$/g, '')
      link.href = url
      link.download = `${safeName || conceptId}-design-spec.json`
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setActionError(err?.message || 'Unable to export design specifications.')
    } finally {
      setIsExportingId(null)
    }
  }

  if (!project) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center py-12">
        <div className="w-full max-w-xl rounded-2xl border border-line-strong/80 bg-offwhite p-8 text-center">
          <h1 className="font-display text-3xl font-semibold text-ink">
            Visual Resource
          </h1>
          <p className="mt-3 text-sm text-ink-muted">
            No active project available. Submit a client request from the
            Dashboard first.
          </p>
          <button
            type="button"
            onClick={onGoToDashboard}
            className="mt-6 rounded-full bg-burgundy px-6 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
          >
            Go to Dashboard
          </button>
        </div>
      </div>
    )
  }

  const hasAnyVisuals =
    visualSuggestions.length > 0 ||
    allVisualItems.length > 0 ||
    designRecommendations.length > 0
  const isVisualSpecsPending =
    jobProgress?.pendingPages?.includes('visual_resources') &&
    (jobProgress.status === 'queued' || jobProgress.status === 'running')
  const isImagesStreaming =
    jobProgress?.pendingPages?.includes('design_images') &&
    (jobProgress.status === 'queued' || jobProgress.status === 'running')

  const resolveDisplayImageUrl = (item, useThumb = false) => {
    let rawUrl =
      item?.imageDataUrl ||
      (useThumb ? item?.thumbnailUrl || item?.imageUrl : item?.imageUrl)
    if (!rawUrl) return ''
    if (rawUrl.startsWith('data:')) {
      return rawUrl
    }
    if (
      item?.templateKey &&
      rawUrl.includes('/designs/') &&
      rawUrl.endsWith('/image') &&
      !rawUrl.includes('template_key=')
    ) {
      rawUrl = `${rawUrl}?template_key=${encodeURIComponent(item.templateKey)}`
    }
    const conceptId = item.conceptId || item.id
    const bust = conceptId ? retryBustById[conceptId] : null
    if (bust) {
      return `${rawUrl}${rawUrl.includes('?') ? '&' : '?'}v=${bust}`
    }
    if (!item?.isCuratedTemplate && (item?.imageSource === 'ai_generated' || item?.imageSource === 'cached_ai')) {
      return `${rawUrl}${rawUrl.includes('?') ? '&' : '?'}source=ai`
    }
    return rawUrl
  }

  const cleanTitle = project.projectTitle || 'this project'

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium tracking-[0.14em] text-burgundy uppercase">
            Visual Resource
          </p>
          <h1 className="mt-1 font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
            Visual Direction &amp; Systems
          </h1>
          <p className="mt-1.5 text-sm text-ink-muted">
            Curated visual concepts, colour palette tokens, and typography pairings tailored for{' '}
            <strong className="font-medium text-ink">{cleanTitle}</strong>.
          </p>
        </div>

        {onShowMoreDesigns && allVisualItems.length > 0 && (
          <div className="flex flex-wrap items-center gap-2.5">
            <SectionRefreshControl
              section="visual_resources"
              label="Visual Resources"
              lastUpdated={
                project.sectionTimestamps?.visual_resources || project.updatedAt
              }
              isRefreshing={Boolean(refreshingSections.visual_resources)}
              disabled={isReanalyzingProject || isLoadingMore}
              error={sectionErrors.visual_resources || ''}
              onRefresh={onRefreshSection}
            />
            <button
              type="button"
              disabled={isLoadingMore || Boolean(refreshingSections.visual_resources)}
              onClick={handleShowMore}
              className="rounded-full bg-burgundy px-5 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:cursor-not-allowed disabled:opacity-55"
            >
              {isLoadingMore ? 'Generating 5 More...' : 'Show More (+5)'}
            </button>
          </div>
        )}
      </header>

      {actionError && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-burgundy-border bg-burgundy-soft px-4 py-3 text-xs text-burgundy sm:text-sm"
        >
          {actionError}
        </div>
      )}

      {isImagesStreaming && jobProgress?.imageProgress && (
        <div
          role="status"
          className="mb-4 rounded-xl border border-line bg-offwhite px-4 py-2.5 text-xs text-ink-muted"
        >
          Generating visual previews ({jobProgress.imageProgress.completed}/
          {jobProgress.imageProgress.total}) — cards update automatically as each image finishes.
        </div>
      )}

      <div className="flex-1 space-y-6">
        {!hasAnyVisuals ? (
          <section className="flex flex-1 items-center justify-center rounded-2xl border border-line-strong/80 bg-offwhite p-10 text-center shadow-[0_8px_24px_rgba(26,22,21,0.04)]">
            <div className="max-w-md space-y-2">
              <p className="font-serif text-xl font-medium text-ink">
                {isVisualSpecsPending
                  ? 'Designing tailored visual concepts...'
                  : 'No visual resources available yet'}
              </p>
              <p className="text-sm leading-relaxed text-ink-muted">
                {isVisualSpecsPending
                  ? 'Design direction, colour tokens, typography, and visual concept previews are preparing in the background.'
                  : 'Project-specific visual concepts, colour palette tokens, and typography pairings will appear here once generated.'}
              </p>
            </div>
          </section>
        ) : (
          <>
            {allVisualItems.length > 0 && (
              <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-4">
                  <div>
                    <h2 className="font-serif text-2xl font-medium text-ink">
                      Generated Visual Concepts
                    </h2>
                    <p className="mt-0.5 text-xs text-ink-muted">
                      Visual directions tailored directly to your project scope.
                    </p>
                  </div>
                  <span className="rounded-full border border-burgundy-border bg-burgundy-soft px-3 py-1 text-xs font-medium text-burgundy">
                    {allVisualItems.length}{' '}
                    {allVisualItems.length === 1 ? 'Visual' : 'Visuals'}
                  </span>
                </div>

                <div className="mt-5 grid gap-5 md:grid-cols-3">
                  {allVisualItems.map((item, idx) => {
                    const conceptId = item.conceptId || item.id || `vis-${idx}`
                    const promptKey = `prompt-${conceptId}`
                    const isCopied = copiedKey === promptKey
                    const isBusy = actionBusyId === conceptId
                    const isRetrying = retryingId === conceptId
                    const imageSrc = resolveDisplayImageUrl(item, true)
                    const showImg = Boolean(imageSrc && !failedImageUrls[imageSrc])
                    const swatchList = [
                      item.colorPalette?.primary_hex,
                      item.colorPalette?.secondary_hex,
                      item.colorPalette?.accent_hex,
                      item.colorPalette?.background_hex,
                    ].filter(Boolean)
                    return (
                      <article
                        key={conceptId}
                        className="flex flex-col overflow-hidden rounded-2xl border border-line bg-cream-elevated transition-colors hover:border-burgundy-border"
                      >
                        {showImg ? (
                          <button
                            type="button"
                            onClick={() => openPreview(item)}
                            className="group relative aspect-[4/3] w-full overflow-hidden border-b border-line bg-champagne/40 text-left"
                            aria-label={`Open ${item.title || 'visual'}`}
                          >
                            <img
                              src={imageSrc}
                              alt={item.title || 'Design preview'}
                              loading="lazy"
                              decoding="async"
                              onError={() =>
                                setFailedImageUrls((prev) => ({
                                  ...prev,
                                  [imageSrc]: true,
                                }))
                              }
                              className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                            />
                            <span className="absolute top-2.5 left-2.5 rounded-full bg-offwhite/92 px-2.5 py-0.5 text-[10px] font-semibold text-ink shadow-sm backdrop-blur-xs">
                              {idx === 0 && (item.relevanceRank ?? 1) === 1
                                ? '#1 Best Match'
                                : `#${item.relevanceRank || idx + 1} · ${formatArchitectureLabel(item.layoutArchitecture)}`}
                            </span>
                            <span className="absolute right-2.5 bottom-2.5 rounded-full border border-line-strong/70 bg-offwhite/90 px-2.5 py-1 text-[11px] font-medium text-ink shadow-sm backdrop-blur-xs">
                              Click to enlarge
                            </span>
                          </button>
                        ) : item.imageStatus === 'pending' || isRetrying ? (
                          <button
                            type="button"
                            onClick={() => openPreview(item)}
                            className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-1.5 border-b border-line bg-champagne/40 px-4 text-center"
                            aria-label={`Open ${item.title || 'visual'}`}
                          >
                            <span className="text-xs font-medium text-ink">
                              {isRetrying
                                ? 'Retrying visual preview...'
                                : 'Generating visual preview...'}
                            </span>
                            <span className="text-[11px] text-ink-muted">
                              Click to view layout mockup
                            </span>
                          </button>
                        ) : (
                          <div className="flex aspect-[4/3] w-full flex-col items-center justify-center gap-2.5 border-b border-line bg-champagne/35 px-4 text-center">
                            <p className="text-xs leading-relaxed text-ink-muted">
                              {item.imageError ||
                                'Preview temporarily unavailable.'}
                            </p>
                            {onRetryDesignImage && item.conceptId && (
                              <button
                                type="button"
                                disabled={isRetrying}
                                onClick={() => handleRetryImage(item.conceptId)}
                                className="rounded-full bg-burgundy px-3.5 py-1.5 text-xs font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:opacity-55"
                              >
                                Retry Image
                              </button>
                            )}
                          </div>
                        )}

                        <div className="flex flex-1 flex-col justify-between p-4">
                          <div>
                            <div className="flex flex-wrap items-center justify-between gap-1.5">
                              <span className="text-[10px] font-semibold tracking-[0.08em] text-burgundy uppercase">
                                {item.designCategory || item.visualStyleSummary || item.category}
                              </span>
                              <div className="flex items-center gap-1">
                                {item.isCuratedTemplate ? (
                                  <span className="rounded-full border border-line bg-offwhite px-2 py-0.5 text-[10px] font-medium text-ink-muted">
                                    Design Blueprint
                                  </span>
                                ) : item.imageSource === 'ai_generated' || item.imageSource === 'cached_ai' ? (
                                  <span className="rounded-full border border-burgundy-border bg-burgundy-soft px-2 py-0.5 text-[10px] font-medium text-burgundy">
                                    Custom Visual
                                  </span>
                                ) : null}
                                {item.isUserEdited && (
                                  <span className="rounded-full border border-line-strong bg-offwhite px-2 py-0.5 text-[10px] font-medium text-ink-muted">
                                    Edited
                                  </span>
                                )}
                              </div>
                            </div>

                            {item.title && (
                              <h3 className="mt-1.5 font-serif text-lg font-medium text-ink">
                                {item.title}
                              </h3>
                            )}
                            {item.visualStyleSummary && (
                              <p className="mt-0.5 text-[11px] font-medium text-ink-muted">
                                Style: {item.visualStyleSummary}
                              </p>
                            )}
                            {(item.whyItSuits || item.description) && (
                              <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-ink-muted">
                                {item.whyItSuits || item.description}
                              </p>
                            )}

                            {(swatchList.length > 0 || item.typography?.heading_font) && (
                              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line/80 bg-offwhite/80 px-2.5 py-1.5">
                                {swatchList.length > 0 && (
                                  <div className="flex items-center gap-1" title="Recommended colour palette">
                                    {swatchList.map((hex, sIdx) => (
                                      <span
                                        key={`${hex}-${sIdx}`}
                                        className="h-3.5 w-3.5 rounded-full border border-line-strong/80"
                                        style={{ backgroundColor: hex }}
                                      />
                                    ))}
                                  </div>
                                )}
                                {item.typography?.heading_font && (
                                  <span className="truncate text-[10px] font-medium text-ink-muted">
                                    {item.typography.heading_font} · {item.typography.body_font || 'Inter'}
                                  </span>
                                )}
                              </div>
                            )}
                          </div>

                          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <button
                                type="button"
                                onClick={() => openPreview(item)}
                                className="rounded-full border border-line-strong bg-offwhite px-3 py-1 text-xs font-medium text-ink transition-colors hover:border-burgundy-border hover:bg-champagne"
                              >
                                Open
                              </button>

                              {onDesignConceptAction && item.conceptId && (
                                <button
                                  type="button"
                                  disabled={isBusy}
                                  aria-pressed={Boolean(item.isSaved)}
                                  onClick={() =>
                                    runConceptAction(item.conceptId, {
                                      action: item.isSaved ? 'unsave' : 'save',
                                    })
                                  }
                                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                                    item.isSaved
                                      ? 'bg-burgundy text-burgundy-contrast'
                                      : 'border border-burgundy-border bg-burgundy-soft text-burgundy hover:bg-burgundy hover:text-burgundy-contrast'
                                  }`}
                                >
                                  {item.isSaved ? 'Saved' : 'Save'}
                                </button>
                              )}

                              {onRetryDesignImage &&
                                item.conceptId &&
                                (item.aiImageState === 'failed' ||
                                  (!showImg && item.imageStatus !== 'pending')) && (
                                  <button
                                    type="button"
                                    disabled={isRetrying}
                                    onClick={() => handleRetryImage(item.conceptId)}
                                    className="rounded-full border border-line-strong bg-offwhite px-2.5 py-1 text-[11px] font-medium text-ink-muted hover:border-burgundy-border hover:text-burgundy disabled:opacity-55"
                                  >
                                    {isRetrying ? 'Retrying...' : 'Retry Image'}
                                  </button>
                                )}
                            </div>

                            {item.prompt && (
                              <button
                                type="button"
                                onClick={() =>
                                  handleCopy(promptKey, item.prompt)
                                }
                                className="inline-flex items-center gap-1 text-xs font-medium text-burgundy hover:text-burgundy-hover"
                              >
                                {isCopied ? (
                                  <>
                                    <CheckIcon className="h-3.5 w-3.5" />
                                    <span>Copied</span>
                                  </>
                                ) : (
                                  <>
                                    <CopyIcon className="h-3.5 w-3.5" />
                                    <span>Copy Prompt</span>
                                  </>
                                )}
                              </button>
                            )}
                          </div>
                        </div>
                      </article>
                    )
                  })}
                </div>
              </section>
            )}

            {(visualSuggestions.length > 0 ||
              layoutStructure.length > 0 ||
              uiComponents.length > 0) && (
              <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
                <div className="grid gap-8 lg:grid-cols-2">
                  <div>
                    <h2 className="font-serif text-2xl font-medium text-ink">
                      Visual Concepts &amp; Direction
                    </h2>
                    {visualSuggestions.length > 0 ? (
                      <div className="mt-4 space-y-3">
                        {visualSuggestions.map((item, idx) => (
                          <div
                            key={item.id || idx}
                            className="rounded-xl border border-line bg-cream-elevated p-4"
                          >
                            {item.title && (
                              <h3 className="font-serif text-lg font-medium text-burgundy">
                                {item.title}
                              </h3>
                            )}
                            {(item.notes || item.description || (typeof item === 'string' ? item : '')) && (
                              <p className="mt-1 text-xs leading-relaxed text-ink-muted sm:text-sm">
                                {item.notes || item.description || (typeof item === 'string' ? item : '')}
                              </p>
                            )}
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="mt-4 text-sm text-ink-muted">
                        No visual direction details available.
                      </p>
                    )}
                  </div>

                  <div>
                    <h2 className="font-serif text-2xl font-medium text-ink">
                      Design References &amp; Structure
                    </h2>
                    <div className="mt-4 space-y-3">
                      {layoutStructure.length > 0 && (
                        <div className="rounded-xl border border-line bg-cream-elevated p-4">
                          <h3 className="text-sm font-semibold text-ink">
                            Page Layout Flow
                          </h3>
                          <p className="mt-1 text-xs leading-relaxed text-ink-muted sm:text-sm">
                            {layoutStructure.join(' · ')}
                          </p>
                        </div>
                      )}
                      {uiComponents.length > 0 && (
                        <div className="rounded-xl border border-line bg-cream-elevated p-4">
                          <h3 className="text-sm font-semibold text-ink">
                            Key UI Components
                          </h3>
                          <p className="mt-1 text-xs leading-relaxed text-ink-muted sm:text-sm">
                            {uiComponents.join(' · ')}
                          </p>
                        </div>
                      )}
                      {layoutStructure.length === 0 &&
                        uiComponents.length === 0 &&
                        designRecommendations.slice(0, 3).map((rec, idx) => (
                          <div
                            key={rec.id || idx}
                            className="rounded-xl border border-line bg-cream-elevated p-4"
                          >
                            <h3 className="text-sm font-semibold text-ink">
                              {rec.title}
                            </h3>
                            <p className="mt-1 text-xs text-ink-muted">
                              {rec.description}
                            </p>
                          </div>
                        ))}
                    </div>
                  </div>
                </div>
              </section>
            )}

            {colorPaletteTokens.length > 0 && (
              <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-serif text-2xl font-medium text-ink">
                    Suggested Colour Palette
                  </h2>
                  <span className="text-xs text-ink-muted">
                    Click any swatch to copy hex
                  </span>
                </div>

                <div className="mt-5 grid gap-4 sm:grid-cols-2 md:grid-cols-5">
                  {colorPaletteTokens.map((swatch) => {
                    const swatchKey = `swatch-${swatch.role}-${swatch.hex}`
                    const isHexCopied = copiedKey === swatchKey
                    return (
                      <button
                        key={swatchKey}
                        type="button"
                        onClick={() => handleCopy(swatchKey, swatch.hex)}
                        className="flex flex-col overflow-hidden rounded-xl border border-line bg-cream-elevated text-left transition-colors hover:border-burgundy-border"
                      >
                        <span
                          className="h-20 w-full border-b border-line"
                          style={{ backgroundColor: swatch.hex }}
                          aria-hidden="true"
                        />
                        <span className="p-3">
                          <span className="block text-xs font-semibold text-ink">
                            {swatch.role}
                          </span>
                          <span className="block text-[11px] text-ink-muted">
                            {swatch.name}
                          </span>
                          <span className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-burgundy">
                            {isHexCopied ? (
                              <>
                                <CheckIcon className="h-3 w-3" />
                                <span>Copied</span>
                              </>
                            ) : (
                              <>
                                <CopyIcon className="h-3 w-3" />
                                <span>{swatch.hex}</span>
                              </>
                            )}
                          </span>
                        </span>
                      </button>
                    )
                  })}
                </div>
              </section>
            )}

            {typographySpec && (
              <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
                <h2 className="font-serif text-2xl font-medium text-ink">
                  Typography Recommendations
                </h2>
                <div className="mt-5 grid gap-5 md:grid-cols-2">
                  <div className="rounded-xl border border-line bg-cream-elevated p-5">
                    <p className="text-[11px] font-semibold tracking-[0.12em] text-burgundy uppercase">
                      Display &amp; Headings
                    </p>
                    <p className="mt-1.5 text-sm font-medium text-ink">
                      {typographySpec.headingFont}
                    </p>
                    <p className="mt-2 font-display text-xl text-ink italic">
                      Clean architectural hierarchy for client conversion.
                    </p>
                  </div>
                  <div className="rounded-xl border border-line bg-cream-elevated p-5">
                    <p className="text-[11px] font-semibold tracking-[0.12em] text-burgundy uppercase">
                      Body &amp; Interface
                    </p>
                    <p className="mt-1.5 text-sm font-medium text-ink">
                      {typographySpec.bodyFont}
                    </p>
                    <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                      {typographySpec.rationale ||
                        'Crisp navigation, structured scope details, and clear calls to action.'}
                    </p>
                  </div>
                </div>
              </section>
            )}
          </>
        )}
      </div>

      <WorkflowFooter
        onPrevious={onPrevious}
        previousLabel="Previous · Clarity Hub"
        onNext={onNext}
        nextLabel="Next · Questions & Checklist"
      />

      {previewItem && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="visual-preview-title"
          className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-ink/45 p-4 backdrop-blur-[2px]"
          onClick={() => {
            setPreviewItemId(null)
            setIsEditingModal(false)
          }}
        >
          <div
            className="w-full max-w-3xl overflow-hidden rounded-2xl border border-line-strong bg-offwhite shadow-[0_20px_50px_rgba(26,22,21,0.22)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4 sm:px-6">
              <div>
                <span className="text-[11px] font-medium tracking-[0.12em] text-burgundy uppercase">
                  {previewItem.designCategory || previewItem.category || 'Visual Design'}
                  {previewItem.layoutArchitecture ? ` · ${previewItem.layoutArchitecture}` : ''}
                </span>
                <h3
                  id="visual-preview-title"
                  className="mt-0.5 font-serif text-xl font-medium text-ink"
                >
                  {previewItem.title || 'Visual Preview'}
                </h3>
              </div>

              <div className="flex items-center gap-2">
                {(previewItem.previewSpec || previewItem.colorPalette?.primary_hex) && (
                  <div className="inline-flex rounded-full border border-line-strong bg-cream-elevated p-0.5 text-xs">
                    {resolveDisplayImageUrl(previewItem) && (
                      <button
                        type="button"
                        onClick={() => setPreviewMode('image')}
                        className={`rounded-full px-3 py-1 font-medium transition-colors ${
                          previewMode === 'image'
                            ? 'bg-burgundy text-burgundy-contrast'
                            : 'text-ink-muted hover:text-ink'
                        }`}
                      >
                        Visual Preview
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setPreviewMode('mockup')}
                      className={`rounded-full px-3 py-1 font-medium transition-colors ${
                        previewMode === 'mockup' || !resolveDisplayImageUrl(previewItem)
                          ? 'bg-burgundy text-burgundy-contrast'
                          : 'text-ink-muted hover:text-ink'
                      }`}
                    >
                      Interactive Mockup
                    </button>
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => {
                    setPreviewItemId(null)
                    setIsEditingModal(false)
                  }}
                  aria-label="Close visual preview"
                  className="rounded-lg p-1.5 text-ink-muted transition-colors hover:bg-champagne hover:text-ink"
                >
                  <CloseIcon className="h-5 w-5" />
                </button>
              </div>
            </div>

            {previewMode === 'mockup' ||
            !resolveDisplayImageUrl(previewItem) ||
            failedImageUrls[resolveDisplayImageUrl(previewItem)] ? (
              <div className="bg-champagne/35 p-4 sm:p-6">
                <WebsiteMockupPreview item={previewItem} />
              </div>
            ) : (
              <div className="bg-champagne/40 p-4 sm:p-6">
                <img
                  src={resolveDisplayImageUrl(previewItem)}
                  alt={previewItem.title || 'Visual preview'}
                  onError={() => {
                    const url = resolveDisplayImageUrl(previewItem)
                    if (url) {
                      setFailedImageUrls((prev) => ({ ...prev, [url]: true }))
                    }
                  }}
                  className="mx-auto max-h-[48dvh] w-full rounded-xl border border-line object-contain"
                />
              </div>
            )}

            {!resolveDisplayImageUrl(previewItem) && previewItem.imageError && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-champagne/30 px-6 py-4 text-xs text-ink-muted">
                <span>{previewItem.imageError}</span>
                {onRetryDesignImage && previewItem.conceptId && (
                  <button
                    type="button"
                    disabled={retryingId === previewItem.conceptId}
                    onClick={() => handleRetryImage(previewItem.conceptId)}
                    className="rounded-full bg-burgundy px-3.5 py-1.5 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover"
                  >
                    {retryingId === previewItem.conceptId ? 'Retrying...' : 'Retry Image'}
                  </button>
                )}
              </div>
            )}

            <div className="space-y-4 border-t border-line px-5 py-4 sm:px-6">
              {previewItem.colorPalette?.primary_hex && (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-medium text-ink">Palette:</span>
                  {[
                    previewItem.colorPalette.primary_hex,
                    previewItem.colorPalette.secondary_hex,
                    previewItem.colorPalette.accent_hex,
                    previewItem.colorPalette.background_hex,
                    previewItem.colorPalette.text_hex,
                  ]
                    .filter(Boolean)
                    .map((hex) => (
                      <span
                        key={hex}
                        className="inline-flex items-center gap-1.5 rounded-full border border-line bg-cream-elevated px-2.5 py-0.5 text-ink"
                      >
                        <span
                          className="h-3 w-3 rounded-full border border-line-strong"
                          style={{ backgroundColor: hex }}
                          aria-hidden="true"
                        />
                        <span>{hex}</span>
                      </span>
                    ))}
                </div>
              )}

              {isEditingModal ? (
                <form onSubmit={handleSaveModalEdit} className="space-y-3">
                  <div>
                    <label
                      htmlFor="edit-concept-name"
                      className="mb-1 block text-xs font-medium text-ink-muted uppercase"
                    >
                      Concept Name
                    </label>
                    <input
                      id="edit-concept-name"
                      type="text"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="edit-concept-notes"
                      className="mb-1 block text-xs font-medium text-ink-muted uppercase"
                    >
                      Editable Design Notes
                    </label>
                    <textarea
                      id="edit-concept-notes"
                      rows={3}
                      value={editNotes}
                      onChange={(e) => setEditNotes(e.target.value)}
                      className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                    />
                  </div>
                  <div className="flex flex-wrap justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setIsEditingModal(false)}
                      className="rounded-full border border-line-strong px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      disabled={actionBusyId === (previewItem.conceptId || previewItem.id)}
                      className="rounded-full bg-burgundy px-4 py-1.5 text-xs font-medium text-burgundy-contrast hover:bg-burgundy-hover"
                    >
                      Save User Edits
                    </button>
                  </div>
                </form>
              ) : (
                <>
                  {(previewItem.description || previewItem.prompt) && (
                    <p className="text-xs leading-relaxed text-ink-muted sm:text-sm">
                      {previewItem.description || previewItem.prompt}
                    </p>
                  )}

                  {onDesignConceptAction && previewItem.conceptId && (
                    <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line pt-3">
                      {resolveDisplayImageUrl(previewItem) && (
                        <a
                          href={resolveDisplayImageUrl(previewItem)}
                          download={`${previewItem.title || previewItem.conceptId}.${previewItem.isCuratedTemplate ? 'svg' : 'png'}`}
                          target="_blank"
                          rel="noreferrer"
                          className="rounded-full border border-line-strong bg-offwhite px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne"
                        >
                          Download Image
                        </a>
                      )}
                      {onRetryDesignImage && previewItem.conceptId && previewItem.isCuratedTemplate && (
                        <button
                          type="button"
                          disabled={retryingId === previewItem.conceptId}
                          onClick={() => handleRetryImage(previewItem.conceptId)}
                          className="rounded-full border border-line-strong bg-offwhite px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                        >
                          {retryingId === previewItem.conceptId ? 'Generating...' : 'Generate Custom Visual'}
                        </button>
                      )}
                      {onExportConcept && (
                        <button
                          type="button"
                          disabled={isExportingId === previewItem.conceptId}
                          onClick={() => handleExportConcept(previewItem)}
                          className="rounded-full border border-line-strong bg-offwhite px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne disabled:opacity-55"
                        >
                          {isExportingId === previewItem.conceptId
                            ? 'Exporting...'
                            : 'Export JSON / CSS'}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setIsEditingModal(true)}
                        className="rounded-full border border-line-strong bg-offwhite px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne"
                      >
                        Edit Concept Specs
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          runConceptAction(previewItem.conceptId, {
                            action: 'copy',
                          })
                        }
                        className="rounded-full border border-line-strong bg-offwhite px-4 py-1.5 text-xs font-medium text-ink hover:bg-champagne"
                      >
                        Duplicate Copy
                      </button>
                      {previewItem.isUserEdited && (
                        <button
                          type="button"
                          onClick={() =>
                            runConceptAction(previewItem.conceptId, {
                              action: 'reset_edits',
                            })
                          }
                          className="rounded-full border border-burgundy-border bg-burgundy-soft px-4 py-1.5 text-xs font-medium text-burgundy hover:bg-burgundy hover:text-burgundy-contrast"
                        >
                          Reset to Original
                        </button>
                      )}
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
