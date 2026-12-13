import {
  createEmptyClarityHub,
  createEmptyProjectAnalysis,
  createEmptyProjectBrief,
  createEmptyQuestionsAndChecklist,
  createEmptyVisualResources,
} from '../types/models.js'

const API_BASE = (import.meta.env?.VITE_API_BASE_URL || '').replace(/\/$/, '')
const SHORT_API_TIMEOUT_MS = 30 * 1000
const SECTION_REFRESH_TIMEOUT_MS = 3 * 60 * 1000
const JOB_POLL_INTERVAL_MS = 1200
const JOB_MAX_WAIT_MS = 45 * 60 * 1000

const SESSION_TOKEN_STORAGE_KEY = 'clarivio_session_token'

function getTokenStorage() {
  if (typeof window === 'undefined') return null
  return window.sessionStorage || window.localStorage || null
}

export function getSessionToken() {
  const storage = getTokenStorage()
  if (!storage) return ''
  try {
    const token = storage.getItem(SESSION_TOKEN_STORAGE_KEY) || ''
    if (!token && window.sessionStorage && window.localStorage) {
      window.localStorage.removeItem(SESSION_TOKEN_STORAGE_KEY)
    }
    return token
  } catch {
    return ''
  }
}

export function setSessionToken(token) {
  const storage = getTokenStorage()
  if (!storage) return
  try {
    if (token && String(token).trim()) {
      storage.setItem(SESSION_TOKEN_STORAGE_KEY, String(token).trim())
    } else {
      storage.removeItem(SESSION_TOKEN_STORAGE_KEY)
    }
    if (window.sessionStorage && window.localStorage) {
      window.localStorage.removeItem(SESSION_TOKEN_STORAGE_KEY)
    }
  } catch {
    // Ignore storage quota or restricted environment errors
  }
}

function resolveApiUrl(path = '') {
  if (!path) return ''
  if (/^https?:\/\//i.test(path)) return path
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  return `${API_BASE}${normalizedPath}`
}

async function requestJson(
  path,
  { method = 'GET', body = null, timeoutMs = SHORT_API_TIMEOUT_MS } = {}
) {
  const controller = new AbortController()
  const timerId = globalThis.setTimeout(() => controller.abort(), timeoutMs)
  const token = getSessionToken()
  const headers = {}
  if (body !== null) {
    headers['Content-Type'] = 'application/json'
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  try {
    const response = await fetch(resolveApiUrl(path), {
      method,
      headers: Object.keys(headers).length > 0 ? headers : undefined,
      body: body !== null ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    })

    const rawText = await response.text()
    let data = null
    if (rawText) {
      try {
        data = JSON.parse(rawText)
      } catch {
        data = { detail: rawText }
      }
    }

    if (!response.ok) {
      if (response.status === 401 && token && !path.includes('/auth/')) {
        setSessionToken('')
      }
      const detail =
        data?.detail ||
        data?.message ||
        `Backend request failed with HTTP ${response.status}.`
      const error = new Error(detail)
      error.status = response.status
      throw error
    }

    return data
  } catch (err) {
    if (err?.name === 'AbortError') {
      throw new Error(
        'The request timed out while contacting the CLARIVIO Backend.',
        { cause: err }
      )
    }
    throw err
  } finally {
    globalThis.clearTimeout(timerId)
  }
}

function sleep(ms, signal) {
  return new Promise((resolve) => {
    if (signal?.aborted) {
      resolve()
      return
    }
    const timerId = globalThis.setTimeout(resolve, ms)
    if (signal) {
      signal.addEventListener(
        'abort',
        () => {
          globalThis.clearTimeout(timerId)
          resolve()
        },
        { once: true }
      )
    }
  })
}

function buildJobMeta(status) {
  return {
    jobId: status?.job_id || null,
    jobType: status?.job_type || null,
    projectId: status?.project_id || null,
    status: status?.status || 'running',
    stage: status?.stage || '',
    stageKey: status?.stage_key || '',
    readyStages: Array.isArray(status?.ready_stages) ? status.ready_stages : [],
    pendingPages: Array.isArray(status?.pending_pages) ? status.pending_pages : [],
    imageProgress: status?.image_progress || null,
  }
}

async function runBackgroundJob(
  submitPath,
  body,
  {
    resolveOnStage = null,
    mapPartial = null,
    mapFinal = null,
    onProgress = null,
    onError = null,
    signal = null,
  } = {}
) {
  const initialJob = await requestJson(submitPath, {
    method: 'POST',
    body,
    timeoutMs: SHORT_API_TIMEOUT_MS,
  })

  const applyFinalMap = (raw) => (mapFinal ? mapFinal(raw) : raw)
  const applyPartialMap = (raw) =>
    mapPartial ? mapPartial(raw) : applyFinalMap(raw)

  if (initialJob?.status === 'completed' && initialJob.result) {
    const mapped = applyFinalMap(initialJob.result)
    onProgress?.(mapped, { ...buildJobMeta(initialJob), pendingPages: [] })
    return mapped
  }

  const initialMeta = buildJobMeta(initialJob)
  const initialMapped = initialJob?.partial_result
    ? applyPartialMap(initialJob.partial_result)
    : null
  onProgress?.(initialMapped, initialMeta)

  const startedAt = Date.now()
  let lastSnapshotKey = ''
  let earlyResolved = Boolean(
    resolveOnStage && initialMapped && initialMeta.readyStages.includes(resolveOnStage)
  )
  let earlyPromiseResolved = false

  return new Promise((resolve, reject) => {
    const safeResolve = (value) => {
      if (!earlyPromiseResolved) {
        earlyPromiseResolved = true
        resolve(value)
      }
    }
    const safeReject = (err) => {
      if (!earlyPromiseResolved) {
        earlyPromiseResolved = true
        reject(err)
      } else {
        onError?.(err, { jobId: initialJob.job_id })
      }
    }

    if (earlyResolved && initialMapped) {
      safeResolve(initialMapped)
    }

    ;(async () => {
      try {
        while (Date.now() - startedAt < JOB_MAX_WAIT_MS) {
          if (signal?.aborted) {
            const abortErr = new Error('Background AI job cancelled.')
            abortErr.name = 'AbortError'
            if (!earlyPromiseResolved) {
              safeReject(abortErr)
            }
            return
          }

          await sleep(JOB_POLL_INTERVAL_MS, signal)
          if (signal?.aborted) {
            const abortErr = new Error('Background AI job cancelled.')
            abortErr.name = 'AbortError'
            if (!earlyPromiseResolved) {
              safeReject(abortErr)
            }
            return
          }

          const status = await requestJson(`/api/jobs/${initialJob.job_id}`, {
            method: 'GET',
            timeoutMs: SHORT_API_TIMEOUT_MS,
          })
          const jobMeta = buildJobMeta(status)
          const snapshotKey = `${status.status}|${status.updated_at}|${status.stage_key}|${status.image_progress?.completed ?? ''}`

          if (status.status === 'completed') {
            const mapped = applyFinalMap(status.result)
            onProgress?.(mapped, { ...jobMeta, pendingPages: [] })
            safeResolve(mapped)
            return
          }

          if (status.status === 'failed') {
            const err = new Error(status.error || 'AI background job failed.')
            err.status = status.error_status || 500
            safeReject(err)
            return
          }

          if (status.status === 'cancelled') {
            const err = new Error('AI background job was cancelled.')
            err.status = 499
            safeReject(err)
            return
          }

          if (snapshotKey !== lastSnapshotKey) {
            lastSnapshotKey = snapshotKey
            const mappedPartial = status.partial_result
              ? applyPartialMap(status.partial_result)
              : null
            onProgress?.(mappedPartial, jobMeta)

            if (
              !earlyResolved &&
              resolveOnStage &&
              mappedPartial &&
              jobMeta.readyStages.includes(resolveOnStage)
            ) {
              earlyResolved = true
              safeResolve(mappedPartial)
            }
          }
        }

        throw new Error(
          'AI processing exceeded the 45-minute maximum wait window. Please check Backend logs.'
        )
      } catch (err) {
        safeReject(err)
      }
    })()
  })
}

export function buildMessageWithAttachments(rawMessage = '', attachments = []) {
  const trimmed = rawMessage.trim()
  const readableAttachments = (attachments || []).filter(
    (att) => typeof att?.contentText === 'string' && att.contentText.trim()
  )
  if (readableAttachments.length === 0) {
    return trimmed
  }

  const blocks = readableAttachments.map(
    (att) =>
      `[Attached file: ${att.name}]\n${att.contentText.trim().slice(0, 8000)}`
  )
  return `${trimmed}\n\n${blocks.join('\n\n')}`
}

function isRawOrGenericTitle(title = '') {
  const cleaned = String(title || '').replace(/\s+/g, ' ').trim()
  if (!cleaned) return true
  const lower = cleaned.toLowerCase()
  if (
    lower === 'untitled project' ||
    lower === 'project brief' ||
    lower === 'project overview' ||
    lower === 'new project' ||
    lower === 'hi'
  ) {
    return true
  }
  if (cleaned.endsWith('...') || cleaned.length > 64) return true
  return /^(hi|hello|hey|dear|i'm|im|i am|i need|we need|we want|looking for|can you|please)\b/i.test(
    lower
  )
}

function formatRequirementEntry(req) {
  const quotes = Array.isArray(req.evidence)
    ? req.evidence
        .map((ev) => ev?.quote?.trim())
        .filter(Boolean)
        .slice(0, 2)
    : []
  const quoteText = quotes.length > 0 ? ` — Evidence: "${quotes.join('"; "')}"` : ''
  return {
    id: req.id,
    title: req.title,
    description: req.description,
    evidence: quotes,
    category: req.category,
    status: req.status,
    text: `${req.title}: ${req.description}${quoteText}`,
  }
}

function capitalizeWord(text = '') {
  if (!text) return ''
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function mapDesignConceptsToVisualCards(concepts = []) {
  return concepts.map((concept, idx) => {
    const palette = concept.color_palette || {}
    const typo = concept.typography || {}
    const layout = Array.isArray(concept.layout_blueprint)
      ? concept.layout_blueprint
      : []

    return {
      id: concept.concept_id || `concept_${idx + 1}`,
      conceptId: concept.concept_id || `concept_${idx + 1}`,
      category:
        (Array.isArray(concept.style_tags) && concept.style_tags.join(' · ')) ||
        `Concept ${idx + 1}`,
      title: concept.name || `Design Concept ${idx + 1}`,
      prompt: concept.image_prompt || concept.prompt_or_template_notes || '',
      description: concept.fit_reason || '',
      designCategory: concept.design_category || '',
      layoutArchitecture: concept.layout_architecture || '',
      visualStyleSummary: concept.visual_style_summary || '',
      whyItSuits: concept.why_it_suits || concept.fit_reason || '',
      relevanceRank: concept.relevance_rank ?? idx + 1,
      relevanceScore: concept.relevance_score ?? null,
      previewSpec: concept.preview_spec || null,
      imageUrl: concept.image_url ? resolveApiUrl(concept.image_url) : '',
      thumbnailUrl: concept.thumbnail_url
        ? resolveApiUrl(concept.thumbnail_url)
        : concept.image_url
          ? resolveApiUrl(concept.image_url)
          : '',
      imageStatus: concept.image_status || 'pending',
      imageError: concept.image_error || '',
      imageSource: concept.image_source || 'none',
      isCuratedTemplate: Boolean(concept.is_curated_template),
      templateKey: concept.template_key || null,
      aiImageState: concept.ai_image_state || 'idle',
      isSaved: Boolean(concept.is_saved),
      isUserEdited: Boolean(concept.is_user_edited),
      batchNumber: concept.batch_number || 1,
      colorPalette: palette,
      typography: typo,
      layoutBlueprint: layout,
      rawNotes: concept.prompt_or_template_notes || '',
    }
  })
}

export function buildVisualResourcesFromDesignSuite(design = {}) {
  const intelligence = design.intelligence || {}
  const recommendations = design.recommendations || {}
  const concepts = Array.isArray(design.concepts) ? design.concepts : []

  const visualSuggestions = []
  if (intelligence.website_type) {
    visualSuggestions.push({
      id: 'vis_type',
      title: `Website Type: ${intelligence.website_type}`,
      notes: [
        intelligence.primary_purpose,
        intelligence.target_audience
          ? `Audience: ${intelligence.target_audience}`
          : '',
        Array.isArray(intelligence.key_user_actions) &&
        intelligence.key_user_actions.length > 0
          ? `Key Actions: ${intelligence.key_user_actions.join(', ')}`
          : '',
      ]
        .filter(Boolean)
        .join(' · '),
    })
  }
  if (recommendations.visual_style_direction) {
    visualSuggestions.push({
      id: 'vis_style',
      title: 'Visual Style Direction',
      notes: recommendations.visual_style_direction,
    })
  }

  const paletteRec = recommendations.color_palette || {}
  const colorPaletteTokens = paletteRec.primary_hex
    ? [
        { role: 'Primary', name: 'Primary', hex: paletteRec.primary_hex },
        { role: 'Secondary', name: 'Secondary', hex: paletteRec.secondary_hex },
        { role: 'Accent', name: 'Accent', hex: paletteRec.accent_hex },
        { role: 'Background', name: 'Background', hex: paletteRec.background_hex },
        { role: 'Ink', name: 'Body & Display', hex: paletteRec.text_hex },
      ].filter((swatch) => Boolean(swatch.hex))
    : []

  const typographySpec = recommendations.typography?.heading_font
    ? {
        headingFont: recommendations.typography.heading_font,
        bodyFont: recommendations.typography.body_font || 'Inter',
        rationale: recommendations.typography.pairing_rationale || '',
      }
    : null

  const designRecommendations = []
  if (recommendations.color_palette?.primary_hex) {
    const p = recommendations.color_palette
    designRecommendations.push({
      id: 'rec_palette',
      title: 'Recommended Color Palette',
      description: `Primary ${p.primary_hex}, Secondary ${p.secondary_hex}, Accent ${p.accent_hex}, Background ${p.background_hex}, Text ${p.text_hex} — ${p.mood_explanation || ''}`,
    })
  }
  if (recommendations.typography?.heading_font) {
    const t = recommendations.typography
    designRecommendations.push({
      id: 'rec_typo',
      title: 'Recommended Typography',
      description: `Heading: ${t.heading_font} · Body: ${t.body_font} — ${t.pairing_rationale || ''}`,
    })
  }
  if (Array.isArray(recommendations.layout_structure) && recommendations.layout_structure.length > 0) {
    designRecommendations.push({
      id: 'rec_layout',
      title: 'Recommended Layout Structure',
      description: recommendations.layout_structure.join(' -> '),
    })
  }
  if (
    Array.isArray(recommendations.ui_components_to_prioritize) &&
    recommendations.ui_components_to_prioritize.length > 0
  ) {
    designRecommendations.push({
      id: 'rec_components',
      title: 'UI Components to Prioritize',
      description: recommendations.ui_components_to_prioritize.join(', '),
    })
  }

  return {
    ...createEmptyVisualResources(),
    moodboards: mapDesignConceptsToVisualCards(concepts),
    referenceImages: [],
    visualSuggestions,
    designRecommendations,
    colorPaletteTokens,
    typographySpec,
    telemetryMs: design.telemetry_ms || null,
    layoutStructure: Array.isArray(recommendations.layout_structure)
      ? recommendations.layout_structure
      : [],
    uiComponents: Array.isArray(recommendations.ui_components_to_prioritize)
      ? recommendations.ui_components_to_prioritize
      : [],
  }
}

export function mapBackendAnalysisToFrontendProject(
  backendData,
  existingProject = {}
) {
  const requirements = Array.isArray(backendData.requirements)
    ? backendData.requirements
    : []
  const clarity = backendData.clarity || {}
  const dimensions = Array.isArray(clarity.dimensions) ? clarity.dimensions : []
  const vagueWords = Array.isArray(backendData.vague_words)
    ? backendData.vague_words
    : []
  const contradictions = Array.isArray(backendData.contradictions)
    ? backendData.contradictions
    : []
  const freelancerSuggestions = Array.isArray(backendData.freelancer_suggestions)
    ? backendData.freelancer_suggestions
    : []
  const deliverables = Array.isArray(backendData.deliverables)
    ? backendData.deliverables
    : []
  const clarificationQuestions = Array.isArray(backendData.clarification_questions)
    ? backendData.clarification_questions
    : []
  const design = backendData.design || {}
  const briefReport = backendData.project_brief || {}
  const comparison = backendData.comparison || {}

  // Page 1: New Request
  const scopeChangeItems = Array.isArray(comparison.scope_changes)
    ? comparison.scope_changes.map(
        (sc) => `[Scope ${sc.change_type}] ${sc.area}: ${sc.summary}`
      )
    : []

  const analysis = {
    ...createEmptyProjectAnalysis(),
    aiAnalysis: {
      summary: backendData.summary || '',
      items: scopeChangeItems,
    },
    confirmedInformation: requirements
      .filter((r) => r.status === 'confirmed')
      .map(formatRequirementEntry),
    unclearInformation: requirements
      .filter((r) => r.status === 'unclear')
      .map(formatRequirementEntry),
    missingInformation: requirements
      .filter((r) => r.status === 'missing')
      .map(formatRequirementEntry),
  }

  // Page 2: Clarity Hub
  // Evidence Tracking holds ONLY evidence-backed requirement classifications (never vague-word cards)
  const evidenceTracking = []
  const seenRequirementQuotes = new Set()
  const statusLabelMap = {
    confirmed: 'Confirmed',
    unclear: 'Unclear',
    missing: 'Missing',
  }

  requirements.forEach((req, reqIdx) => {
    const reqTitle = req.title || `Requirement ${reqIdx + 1}`
    const reqCategory = capitalizeWord(req.category || 'general')
    const classification = req.status || 'unclear'
    const classificationLabel = statusLabelMap[classification] || capitalizeWord(classification)
    const reqEvidence = Array.isArray(req.evidence) ? req.evidence : []

    if (classification === 'missing' || reqEvidence.length === 0) {
      evidenceTracking.push({
        id: `${req.id || `req_${reqIdx}`}_missing`,
        requirementId: req.id || `req_${reqIdx}`,
        requirementTitle: reqTitle,
        category: reqCategory,
        classification,
        classificationLabel,
        evidenceStatus:
          classification === 'missing'
            ? 'Not mentioned in client message'
            : 'Needs supporting detail',
        messageId: '',
        source: `${reqCategory} · ${reqTitle} (${classificationLabel})`,
        excerpt: '',
        noEvidenceReason:
          req.description || 'No supporting quotation found in the client message.',
      })
      return
    }

    reqEvidence.forEach((ev, evIdx) => {
      const cleaned = (ev?.quote || '').trim()
      if (!cleaned) return
      const msgId = ev.message_id || 'msg_1'
      const dedupeKey = `${req.id || reqTitle}:${msgId}:${cleaned}`
      if (seenRequirementQuotes.has(dedupeKey)) return
      seenRequirementQuotes.add(dedupeKey)

      evidenceTracking.push({
        id: `${req.id || `req_${reqIdx}`}_ev_${evIdx}`,
        requirementId: req.id || `req_${reqIdx}`,
        requirementTitle: reqTitle,
        category: reqCategory,
        classification,
        classificationLabel,
        evidenceStatus:
          classification === 'confirmed' ? 'Verified quote' : 'Partial mention',
        messageId: msgId,
        source: `${msgId} · ${reqTitle} (${classification})`,
        excerpt: `"${cleaned}"`,
        noEvidenceReason: '',
      })
    })
  })

  const vagueWordDetection = vagueWords.map((vw) => ({
    term: vw.term,
    sentence: vw.source_quote?.quote || '',
    messageId: vw.source_quote?.message_id || 'msg_1',
    reason: vw.why_vague,
    suggestion: vw.clarification_needed,
  }))

  const otherAnalysisResults = [
    ...contradictions.map((c, idx) => ({
      id: c.id || `contra_${idx}`,
      text: `[Contradiction · ${c.severity}] ${c.topic}: ${c.description}`,
    })),
    ...freelancerSuggestions.map((s, idx) => ({
      id: s.id || `sugg_${idx}`,
      text: `[Freelancer Advice · ${s.category}] ${s.title}: ${s.recommendation}`,
    })),
    ...scopeChangeItems.map((line, idx) => ({
      id: `scope_${idx}`,
      text: line,
    })),
  ]

  const clarityHub = {
    ...createEmptyClarityHub(),
    evidenceTracking,
    vagueWordDetection,
    contradictions: contradictions.map((c, idx) => ({
      id: c.id || `contra_${idx}`,
      topic: c.topic || 'Scope conflict',
      severity: c.severity || 'medium',
      description: c.description || '',
      quotes: Array.isArray(c.supporting_statements)
        ? c.supporting_statements.map((s) => s?.quote).filter(Boolean)
        : [],
    })),
    projectClarity:
      typeof clarity.overall_score === 'number'
        ? (() => {
            const clearPct = Math.max(
              0,
              Math.min(100, Math.round(clarity.overall_score))
            )
            const missingPct = 100 - clearPct
            const overallStatus =
              clearPct >= 70
                ? 'High Clarity'
                : clearPct >= 30
                  ? 'Moderate Clarity'
                  : 'Low Clarity'
            return {
              score: clearPct,
              clearPercentage: clearPct,
              missingPercentage: missingPct,
              level: clarity.overall_level || 'missing',
              levelLabel: overallStatus,
              statusLabel: overallStatus,
              summary: `${overallStatus}: ${clearPct}% Information Clear · ${missingPct}% Information Missing`,
              dimensions: dimensions.map((d) => {
                const dimClear = Math.max(
                  0,
                  Math.min(100, Math.round(Number(d.score) || 0))
                )
                const dimMissing = 100 - dimClear
                const dimStatus =
                  dimClear >= 70
                    ? 'High Clarity'
                    : dimClear >= 30
                      ? 'Moderate Clarity'
                      : 'Low Clarity'
                return {
                  label: capitalizeWord(d.dimension),
                  score: dimClear,
                  clearPercentage: dimClear,
                  missingPercentage: dimMissing,
                  level: d.level || 'missing',
                  levelLabel: dimStatus,
                  statusLabel: dimStatus,
                  confirmedFacts: d.confirmed_facts || [],
                  gaps: d.gaps || [],
                  evidence: Array.isArray(d.evidence)
                    ? d.evidence.map((ev) => ev?.quote).filter(Boolean)
                    : [],
                }
              }),
            }
          })()
        : null,
    otherAnalysisResults,
  }

  // Page 3: Visual Resources
  const visualResources = {
    ...buildVisualResourcesFromDesignSuite(design),
    selectedConceptId: backendData.design_selection?.concept_id || null,
    selectedStyle: backendData.design_selection?.selected_style || null,
  }

  // Page 4: Questions & Checklist
  const checklistItems = deliverables.map((d) => ({
    id: d.id,
    text: d.title,
    description: d.description || '',
    category: d.category || 'general',
    completed: Boolean(d.freelancer_completed),
    clientConfirmed: Boolean(d.client_confirmed),
    freelancerCompleted: Boolean(d.freelancer_completed),
    origin: d.origin || 'ai_suggested',
  }))
  const completedCount = checklistItems.filter((item) => item.completed).length
  const totalCount = checklistItems.length
  const savedAnswers = Array.isArray(backendData.clarification_answers)
    ? backendData.clarification_answers
    : []
  const answerByQuestion = Object.fromEntries(
    savedAnswers
      .filter((item) => item?.question && item?.answer)
      .map((item) => [String(item.question).trim().toLowerCase(), String(item.answer).trim()])
  )
  const questionsAndChecklist = {
    ...createEmptyQuestionsAndChecklist(),
    clarificationQuestions: clarificationQuestions.map((q) => ({
      id: q.id,
      text: q.question,
      targetArea: q.target_area,
      priority: q.priority,
      whyItMatters: q.why_it_matters,
      savedAnswer:
        answerByQuestion[String(q.question || '').trim().toLowerCase()] || '',
    })),
    clarificationAnswers: savedAnswers,
    recommendations: freelancerSuggestions.map((s) => ({
      id: s.id,
      category: s.category || 'recommendation',
      title: s.title,
      recommendation: s.recommendation,
      rationale: s.rationale,
    })),
    deliverablesChecklist: checklistItems,
    completionStatus: {
      completed: completedCount,
      total: totalCount,
      percentage: totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0,
    },
  }

  // Page 5: Project Brief (preserving fact vs AI suggestion separation)
  const dimByName = Object.fromEntries(dimensions.map((d) => [d.dimension, d]))
  const timelineDim = dimByName.timeline || {}
  const constraintsDim = dimByName.constraints || {}
  const contentDim = dimByName.content || {}
  const paletteRec = design.recommendations?.color_palette || {}
  const typoRec = design.recommendations?.typography || {}
  const intelligence = design.intelligence || {}

  const confirmedDesignReqs = requirements
    .filter((r) => r.status === 'confirmed' && r.category === 'design')
    .map((r) => r.title)
  const unclearDesignReqs = requirements
    .filter((r) => r.status === 'unclear' && r.category === 'design')
    .map((r) => r.title)

  const confirmedCount = deliverables.filter((d) => d.client_confirmed).length
  const aiCount = deliverables.length - confirmedCount

  const customBriefTitle = backendData.custom_brief?.projectOverview?.projectTitle?.trim()
  const confirmedTitleFallback =
    analysis.confirmedInformation[0]?.title
      ? `${analysis.confirmedInformation[0].title} Project`
      : ''
  const derivedTitle =
    (customBriefTitle && !isRawOrGenericTitle(customBriefTitle) ? customBriefTitle : '') ||
    (backendData.project_title && !isRawOrGenericTitle(backendData.project_title)
      ? backendData.project_title
      : '') ||
    (intelligence.website_type && !isRawOrGenericTitle(intelligence.website_type)
      ? intelligence.website_type
      : '') ||
    (existingProject.projectTitle && !isRawOrGenericTitle(existingProject.projectTitle)
      ? existingProject.projectTitle
      : '') ||
    confirmedTitleFallback ||
    'Project Overview'

  const budgetDim = dimByName.budget || {}
  const evidenceQuotes = Array.isArray(backendData.evidence)
    ? backendData.evidence
        .map((ev) => (ev?.source ? `"${ev.source}"` : ''))
        .filter(Boolean)
    : []

  const generatedBrief = {
    ...createEmptyProjectBrief(),
    projectOverview: {
      projectTitle: derivedTitle,
      projectType: briefReport.project_type_and_goal || intelligence.website_type || '',
      projectDescription: briefReport.executive_overview || backendData.summary || '',
      requirementsSummary:
        (briefReport.confirmed_scope_highlights || []).join('; ') ||
        analysis.confirmedInformation.map((i) => i.title).join('; '),
    },
    expectedOutcomes: {
      expectedResults: intelligence.primary_purpose || '',
      projectObjectives:
        (briefReport.confirmed_scope_highlights || []).length > 0
          ? briefReport.confirmed_scope_highlights
          : analysis.confirmedInformation.map((i) => i.title),
      expectedFunctionality:
        Array.isArray(intelligence.key_user_actions) &&
        intelligence.key_user_actions.length > 0
          ? intelligence.key_user_actions
          : deliverables.map((d) => d.title),
    },
    designDirection: {
      confirmedVisualPreferences:
        confirmedDesignReqs.length > 0
          ? confirmedDesignReqs.join('; ')
          : 'Not specified',
      colourPreferences: paletteRec.primary_hex
        ? `${paletteRec.primary_hex}, ${paletteRec.secondary_hex}, ${paletteRec.accent_hex}, ${paletteRec.background_hex}, ${paletteRec.text_hex}`
        : '',
      typographyPreferences: typoRec.heading_font
        ? `${typoRec.heading_font} + ${typoRec.body_font}`
        : '',
      designReferences: (design.concepts || [])
        .slice(0, 5)
        .map((c) => `${c.name}: ${c.fit_reason}`),
      unconfirmedDesignPreferences: [
        ...unclearDesignReqs,
        ...vagueWords.map((v) => `"${v.term}"`),
      ].join(', '),
    },
    timeline: {
      projectDeadline:
        Array.isArray(timelineDim.confirmed_facts) &&
        timelineDim.confirmed_facts.length > 0
          ? timelineDim.confirmed_facts.join('; ')
          : '',
      expectedDuration:
        Array.isArray(budgetDim.confirmed_facts) &&
        budgetDim.confirmed_facts.length > 0
          ? `Budget: ${budgetDim.confirmed_facts.join('; ')}`
          : '',
      milestones: briefReport.recommended_next_steps || [],
      deliverySchedule: briefReport.budget_and_timeline_status || '',
    },
    questionsForClient: clarificationQuestions.map((q) => q.question),
    constraintsAndNotes: {
      missingResources: [
        ...analysis.missingInformation.map((m) => m.title),
        ...(contentDim.gaps || []),
      ]
        .filter(Boolean)
        .join('; '),
      unconfirmedRequirements: (briefReport.key_unknowns_and_risks || []).join('; '),
      projectLimitations: [
        ...(constraintsDim.confirmed_facts || []),
        ...(constraintsDim.gaps || []),
      ].join('; '),
      importantDependencies: freelancerSuggestions
        .map((s) => `${s.title}: ${s.recommendation}`)
        .join(' | '),
      itemsRequiringApproval: `${deliverables.length} deliverables (${confirmedCount} client-confirmed, ${aiCount} recommended)`,
    },
    structuredDetails: {
      confirmedRequirements: analysis.confirmedInformation.map((i) => i.title),
      unclearRequirements: analysis.unclearInformation.map((i) => i.title),
      missingInformation: analysis.missingInformation.map((i) => i.title),
      evidence: evidenceQuotes,
      budget:
        Array.isArray(budgetDim.confirmed_facts) && budgetDim.confirmed_facts.length > 0
          ? budgetDim.confirmed_facts.join('; ')
          : '',
      visualConcepts: (design.concepts || []).map((c) => c.name).filter(Boolean),
    },
  }

  const projectBrief =
    backendData.custom_brief && typeof backendData.custom_brief === 'object'
      ? { ...generatedBrief, ...backendData.custom_brief }
      : generatedBrief

  const combinedOriginalMessage =
    Array.isArray(backendData.message_history) &&
    backendData.message_history.length > 0
      ? backendData.message_history
          .map((m, i) =>
            backendData.message_history.length > 1
              ? `[Message ${i + 1}] ${m.text}`
              : m.text
          )
          .join('\n\n')
      : existingProject.originalClientMessage || backendData.message || ''

  return {
    projectId: backendData.project_id,
    userId: backendData.user_id || existingProject.userId || 'guest',
    projectTitle: derivedTitle,
    originalClientMessage: combinedOriginalMessage,
    attachments: backendData.attachments || existingProject.attachments || [],
    createdAt:
      existingProject.createdAt ||
      backendData.created_at ||
      new Date().toISOString(),
    updatedAt: backendData.analyzed_at || new Date().toISOString(),
    status: backendData.status || existingProject.status || 'In Progress',
    versionNumber: backendData.analysis_version || 1,
    hasCustomBrief: Boolean(backendData.custom_brief),
    sectionTimestamps:
      backendData.section_timestamps &&
      typeof backendData.section_timestamps === 'object'
        ? backendData.section_timestamps
        : {},
    analysis,
    clarityHub,
    visualResources,
    questionsAndChecklist,
    projectBrief,
    aiMeta: {
      modelUsed: backendData.model_used,
      comparison,
      messageHistory: backendData.message_history || [],
      projectBriefRaw: briefReport,
      designIntelligence: design.intelligence || null,
      designRecommendations: design.recommendations || null,
    },
  }
}

export const clarivioBackendAdapters = {
  auth: {
    async login({ email, password }) {
      const data = await requestJson('/api/auth/login', {
        method: 'POST',
        body: { email, password },
      })
      if (data?.sessionToken) {
        setSessionToken(data.sessionToken)
      }
      return data
    },

    async signUp({ fullName, username, email, password }) {
      const data = await requestJson('/api/auth/signup', {
        method: 'POST',
        body: { fullName, username, email, password },
      })
      if (data?.sessionToken) {
        setSessionToken(data.sessionToken)
      }
      return data
    },

    async startGuest(userId = 'guest') {
      const data = await requestJson('/api/auth/guest', {
        method: 'POST',
        body: { user_id: userId },
      })
      if (data?.sessionToken) {
        setSessionToken(data.sessionToken)
      }
      return data
    },

    async logout() {
      try {
        return await requestJson('/api/auth/logout', {
          method: 'POST',
        })
      } finally {
        setSessionToken('')
      }
    },
  },

  users: {
    async updateProfile(userId, nextUser) {
      return requestJson(`/api/users/${encodeURIComponent(userId)}`, {
        method: 'PUT',
        body: {
          fullName: nextUser.fullName,
          username: nextUser.username,
          email: nextUser.email,
          contactNumber: nextUser.contactNumber,
          profilePicture: nextUser.profilePicture,
          preferredLanguage: nextUser.preferredLanguage,
          themePreference: nextUser.themePreference,
        },
      })
    },
  },

  aiAgent: {
    async cancelJob(jobId) {
      if (!jobId) return null
      try {
        return await requestJson(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
          method: 'POST',
          timeoutMs: SHORT_API_TIMEOUT_MS,
        })
      } catch {
        return null
      }
    },

    async analyzeRequest(
      project,
      { onProgress = null, onError = null, signal = null, resolveOnStage = null } = {}
    ) {
      const enrichedMessage = buildMessageWithAttachments(
        project.originalClientMessage,
        project.attachments
      )
      const mapProject = (data) =>
        data ? mapBackendAnalysisToFrontendProject(data, project) : null

      return runBackgroundJob(
        '/api/jobs/analyze',
        {
          project_id: project.projectId,
          user_id: project.userId,
          project_title: project.projectTitle,
          attachments: (project.attachments || []).map(
            ({ id, name, size, type, isTextReadable }) => ({
              id,
              name,
              size,
              type,
              isTextReadable: Boolean(isTextReadable),
            })
          ),
          new_message: enrichedMessage,
          generate_images: true,
        },
        {
          resolveOnStage,
          mapPartial: mapProject,
          mapFinal: mapProject,
          onProgress,
          onError,
          signal,
        }
      )
    },

    async sendFollowUp(
      project,
      followUpMessage,
      { onProgress = null, onError = null, signal = null, resolveOnStage = null } = {}
    ) {
      const mapProject = (data) =>
        data ? mapBackendAnalysisToFrontendProject(data, project) : null

      return runBackgroundJob(
        '/api/jobs/analyze',
        {
          project_id: project.projectId,
          user_id: project.userId,
          new_message: followUpMessage,
          generate_images: true,
        },
        {
          resolveOnStage,
          mapPartial: mapProject,
          mapFinal: mapProject,
          onProgress,
          onError,
          signal,
        }
      )
    },

    async submitClarifications(
      { projectId, userId, answers, reanalyze = true },
      { onProgress = null, onError = null, signal = null, resolveOnStage = null } = {}
    ) {
      const mapClarificationResponse = (response) => {
        if (!response) return null
        return {
          answers: response.answers || [],
          updatedProject: response.updated_analysis
            ? mapBackendAnalysisToFrontendProject(response.updated_analysis, {
                projectId,
                userId,
              })
            : null,
        }
      }

      return runBackgroundJob(
        '/api/jobs/clarifications',
        {
          project_id: projectId,
          user_id: userId,
          answers,
          reanalyze,
          generate_images: false,
        },
        {
          resolveOnStage,
          mapPartial: mapClarificationResponse,
          mapFinal: mapClarificationResponse,
          onProgress,
          onError,
          signal,
        }
      )
    },

    async showMoreDesigns(
      projectId,
      count = 5,
      { onProgress = null, onError = null, signal = null, resolveOnStage = null } = {}
    ) {
      const mapDesignResult = (response) => {
        if (!response) return null
        const concepts = response.newly_generated_concepts || response.design_suite?.concepts || []
        return {
          newlyGeneratedConcepts: mapDesignConceptsToVisualCards(concepts),
          visualResources: buildVisualResourcesFromDesignSuite(
            response.design_suite || {}
          ),
          totalConcepts:
            response.total_concepts ||
            (response.design_suite?.concepts?.length ?? 0),
        }
      }

      return runBackgroundJob(
        '/api/jobs/design-concepts/more',
        {
          project_id: projectId,
          count,
          generate_images: true,
        },
        {
          resolveOnStage,
          mapPartial: mapDesignResult,
          mapFinal: mapDesignResult,
          onProgress,
          onError,
          signal,
        }
      )
    },

    async designConceptAction(payload) {
      const response = await requestJson('/api/design-concepts/action', {
        method: 'POST',
        timeoutMs: SHORT_API_TIMEOUT_MS,
        body: payload,
      })
      return {
        concept: mapDesignConceptsToVisualCards([response.concept])[0],
        visualResources: buildVisualResourcesFromDesignSuite(
          response.design_suite || {}
        ),
        totalConcepts: response.total_concepts || 0,
      }
    },

    async exportDesignConcept(projectId, conceptId) {
      const res = await requestJson(
        `/api/projects/${encodeURIComponent(projectId)}/designs/${encodeURIComponent(conceptId)}/export`
      )
      return {
        ...res,
        image_url: res.image_url ? resolveApiUrl(res.image_url) : null,
      }
    },

    async retryDesignImage(projectId, conceptId) {
      const response = await requestJson(
        `/api/projects/${encodeURIComponent(projectId)}/designs/${encodeURIComponent(conceptId)}/retry-image`,
        {
          method: 'POST',
          timeoutMs: 120 * 1000,
        }
      )
      return {
        concept: mapDesignConceptsToVisualCards([response.concept])[0],
        visualResources: buildVisualResourcesFromDesignSuite(
          response.design_suite || {}
        ),
        totalConcepts: response.total_concepts || 0,
      }
    },

    async saveChecklist(projectId, items) {
      return requestJson('/api/checklist', {
        method: 'POST',
        timeoutMs: SHORT_API_TIMEOUT_MS,
        body: {
          project_id: projectId,
          items: items.map((item) => ({
            id: item.id,
            title: item.title || item.text,
            description: item.description || '',
            category: item.category || 'custom',
            client_confirmed: Boolean(item.clientConfirmed),
            freelancer_completed: Boolean(item.completed),
            origin: item.origin || (item.clientConfirmed ? 'client_confirmed' : 'ai_suggested'),
          })),
        },
      })
    },

    async getProjectHistory(projectId) {
      return requestJson(
        `/api/projects/${encodeURIComponent(projectId)}/history`
      )
    },

    async getReportVersion(projectId, version, existingProject = {}) {
      const raw = await requestJson(
        `/api/projects/${encodeURIComponent(projectId)}/reports/${version}`
      )
      return mapBackendAnalysisToFrontendProject(raw, existingProject)
    },

    async updateDeliverableStatus({
      projectId,
      deliverableId,
      clientConfirmed,
      freelancerCompleted,
    }) {
      const body = {
        project_id: projectId,
        deliverable_id: deliverableId,
      }
      if (typeof clientConfirmed === 'boolean') {
        body.client_confirmed = clientConfirmed
      }
      if (typeof freelancerCompleted === 'boolean') {
        body.freelancer_completed = freelancerCompleted
      }
      return requestJson('/api/deliverables/status', {
        method: 'POST',
        timeoutMs: SHORT_API_TIMEOUT_MS,
        body,
      })
    },

    async reanalyzeProject(
      project,
      {
        preserveUserEdits = true,
        generateImages = true,
        onProgress = null,
        onError = null,
        signal = null,
        resolveOnStage = null,
      } = {}
    ) {
      const mapProject = (data) =>
        data ? mapBackendAnalysisToFrontendProject(data, project) : null

      return runBackgroundJob(
        '/api/jobs/reanalyze',
        {
          project_id: project.projectId,
          user_id: project.userId,
          generate_images: generateImages,
          preserve_user_edits: preserveUserEdits,
        },
        {
          resolveOnStage,
          mapPartial: mapProject,
          mapFinal: mapProject,
          onProgress,
          onError,
          signal,
        }
      )
    },

    async refreshSection(
      project,
      section,
      { preserveUserEdits = true, generateImages = true } = {}
    ) {
      const raw = await requestJson(
        `/api/projects/${encodeURIComponent(project.projectId)}/refresh-section`,
        {
          method: 'POST',
          timeoutMs: SECTION_REFRESH_TIMEOUT_MS,
          body: {
            section,
            preserve_user_edits: preserveUserEdits,
            generate_images: generateImages,
          },
        }
      )
      return mapBackendAnalysisToFrontendProject(raw, project)
    },
  },

  projects: {
    async list(userId) {
      const rows = await requestJson(
        `/api/projects?user_id=${encodeURIComponent(userId)}`
      )
      if (!Array.isArray(rows)) return []
      return rows.map((row) =>
        mapBackendAnalysisToFrontendProject(row, { userId })
      )
    },

    async update(project) {
      return requestJson(`/api/projects/${encodeURIComponent(project.projectId)}`, {
        method: 'PATCH',
        body: {
          user_id: project.userId,
          project_title: project.projectTitle,
          status: project.status,
          attachments: project.attachments,
        },
      })
    },

    async saveBrief(projectId, brief) {
      return requestJson('/api/brief', {
        method: 'POST',
        timeoutMs: SHORT_API_TIMEOUT_MS,
        body: {
          project_id: projectId,
          brief,
        },
      })
    },
  },
}

export const clarivioSettingsApi = {
  async getPreferences(userId) {
    if (!userId) return null
    return requestJson(`/api/users/${encodeURIComponent(userId)}/preferences`, {
      timeoutMs: SHORT_API_TIMEOUT_MS,
    })
  },

  async savePreferences(userId, payload) {
    return requestJson(`/api/users/${encodeURIComponent(userId)}/preferences`, {
      method: 'PUT',
      timeoutMs: SHORT_API_TIMEOUT_MS,
      body: payload,
    })
  },

  async changePassword(userId, { currentPassword, newPassword }) {
    return requestJson(`/api/users/${encodeURIComponent(userId)}/password`, {
      method: 'POST',
      timeoutMs: SHORT_API_TIMEOUT_MS,
      body: { currentPassword, newPassword },
    })
  },

  async exportAccountData(userId) {
    return requestJson(`/api/users/${encodeURIComponent(userId)}/export`, {
      timeoutMs: SHORT_API_TIMEOUT_MS,
    })
  },

  async deleteAccount(userId, password) {
    return requestJson(`/api/users/${encodeURIComponent(userId)}`, {
      method: 'DELETE',
      timeoutMs: SHORT_API_TIMEOUT_MS,
      body: { password },
    })
  },

  async getStorageSummary(userId) {
    return requestJson(`/api/users/${encodeURIComponent(userId)}/storage`, {
      timeoutMs: SHORT_API_TIMEOUT_MS,
    })
  },

  async clearTemporaryFiles(userId) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/storage/clear-temp`,
      { method: 'POST', timeoutMs: SHORT_API_TIMEOUT_MS }
    )
  },

  async deleteProject(userId, projectId) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/projects/${encodeURIComponent(projectId)}`,
      { method: 'DELETE', timeoutMs: SHORT_API_TIMEOUT_MS }
    )
  },

  async clearChatHistory(userId, projectId) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/projects/${encodeURIComponent(projectId)}/clear-chat`,
      { method: 'POST', timeoutMs: SHORT_API_TIMEOUT_MS }
    )
  },

  async deleteAttachment(userId, projectId, attachmentId) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/projects/${encodeURIComponent(projectId)}/attachments/${encodeURIComponent(attachmentId)}`,
      { method: 'DELETE', timeoutMs: SHORT_API_TIMEOUT_MS }
    )
  },

  async deleteGeneratedImage(userId, projectId, filename) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/projects/${encodeURIComponent(projectId)}/images/${encodeURIComponent(filename)}`,
      { method: 'DELETE', timeoutMs: SHORT_API_TIMEOUT_MS }
    )
  },

  async getIntegrations(userId) {
    return requestJson(`/api/users/${encodeURIComponent(userId)}/integrations`, {
      timeoutMs: SHORT_API_TIMEOUT_MS,
    })
  },

  async connectIntegration(userId, providerId, credential) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/integrations/${encodeURIComponent(providerId)}/connect`,
      {
        method: 'POST',
        timeoutMs: SHORT_API_TIMEOUT_MS,
        body: { credential },
      }
    )
  },

  async disconnectIntegration(userId, providerId) {
    return requestJson(
      `/api/users/${encodeURIComponent(userId)}/integrations/${encodeURIComponent(providerId)}/disconnect`,
      {
        method: 'POST',
        timeoutMs: SHORT_API_TIMEOUT_MS,
      }
    )
  },
}
