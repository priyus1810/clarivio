import assert from 'node:assert/strict'
import test from 'node:test'

import {
  buildMessageWithAttachments,
  buildVisualResourcesFromDesignSuite,
  clarivioBackendAdapters,
  clarivioSettingsApi,
  mapBackendAnalysisToFrontendProject,
  mapDesignConceptsToVisualCards,
} from './backendAdapter.js'

const SAMPLE_BACKEND_OUTPUT = {
  id: 'proj_test_1',
  project_id: 'proj_test_1',
  analysis_version: 2,
  analyzed_at: '2026-12-12T06:00:00Z',
  model_used: 'qwen3.5:4b',
  message_history: [
    {
      message_id: 'msg_1',
      sender: 'client',
      text: 'We want a modern portfolio website with contact form.',
    },
    {
      message_id: 'msg_2',
      sender: 'client',
      text: 'Launch must happen in 4 weeks.',
    },
  ],
  summary: 'Client wants a modern portfolio website with contact form launching in 4 weeks.',
  requirements: [
    {
      id: 'req_1',
      category: 'features',
      title: 'Contact Form',
      description: 'Allow visitors to send inquiries.',
      status: 'confirmed',
      evidence: [
        {
          message_id: 'msg_1',
          quote: 'contact form',
          note: 'Requested explicitly',
        },
      ],
    },
    {
      id: 'req_2',
      category: 'design',
      title: 'Modern aesthetic',
      description: 'Needs visual direction examples.',
      status: 'unclear',
      evidence: [
        {
          message_id: 'msg_1',
          quote: 'modern portfolio website',
          note: 'Subjective style',
        },
      ],
    },
    {
      id: 'req_3',
      category: 'budget',
      title: 'Project budget',
      description: 'No budget stated yet.',
      status: 'missing',
      evidence: [],
    },
  ],
  clarity: {
    overall_score: 52,
    overall_level: 'partial',
    dimensions: [
      {
        dimension: 'features',
        score: 75,
        level: 'clear',
        confirmed_facts: ['Contact form'],
        gaps: [],
        evidence: [],
      },
      {
        dimension: 'timeline',
        score: 70,
        level: 'clear',
        confirmed_facts: ['4 weeks'],
        gaps: [],
        evidence: [],
      },
      {
        dimension: 'budget',
        score: 0,
        level: 'missing',
        confirmed_facts: [],
        gaps: ['Budget unspecified'],
        evidence: [],
      },
      {
        dimension: 'constraints',
        score: 0,
        level: 'missing',
        confirmed_facts: [],
        gaps: ['Hosting unspecified'],
        evidence: [],
      },
      {
        dimension: 'content',
        score: 0,
        level: 'missing',
        confirmed_facts: [],
        gaps: ['Portfolio samples needed'],
        evidence: [],
      },
      {
        dimension: 'responsibilities',
        score: 0,
        level: 'missing',
        confirmed_facts: [],
        gaps: ['Copywriting ownership'],
        evidence: [],
      },
    ],
  },
  vague_words: [
    {
      term: 'modern',
      source_quote: {
        message_id: 'msg_1',
        quote: 'modern portfolio website',
        note: 'Subjective',
      },
      why_vague: 'Modern differs across styles.',
      clarification_needed: 'Share 2 reference websites.',
    },
  ],
  contradictions: [],
  clarification_questions: [
    {
      id: 'q_1',
      target_area: 'budget',
      question: 'What is your approved budget range?',
      why_it_matters: 'Determines scope.',
      priority: 'high',
      linked_requirement_ids: ['req_3'],
    },
  ],
  freelancer_suggestions: [
    {
      id: 'sug_1',
      category: 'scope_protection',
      title: 'Set revision limit',
      recommendation: 'Include 2 design revision rounds.',
      rationale: 'Prevents unbounded tweaks.',
    },
  ],
  deliverables: [
    {
      id: 'deliv_1',
      title: 'Contact Form Integration',
      description: 'Email inquiry form with validation.',
      category: 'features',
      client_confirmed: true,
      freelancer_completed: false,
      origin: 'client_confirmed',
      client_evidence: [
        { message_id: 'msg_1', quote: 'contact form', note: 'Confirmed' },
      ],
    },
    {
      id: 'deliv_2',
      title: 'Mobile Responsive QA',
      description: 'Verify layouts on phone and desktop.',
      category: 'qa',
      client_confirmed: false,
      freelancer_completed: true,
      origin: 'ai_suggested',
      client_evidence: [],
    },
  ],
  design: {
    intelligence: {
      website_type: 'Creative Portfolio Website',
      primary_purpose: 'Showcase case studies and collect inquiries.',
      target_audience: 'Prospective clients',
      key_user_actions: ['Browse portfolio', 'Submit contact form'],
    },
    recommendations: {
      layout_structure: ['Hero', 'Work Grid', 'Contact Form'],
      color_palette: {
        primary_hex: '#1F2937',
        secondary_hex: '#F3F4F6',
        accent_hex: '#D97706',
        background_hex: '#FFFFFF',
        text_hex: '#111827',
        mood_explanation: 'Crisp editorial contrast.',
      },
      typography: {
        heading_font: 'Playfair Display',
        body_font: 'Inter',
        pairing_rationale: 'Clean contrast.',
      },
      visual_style_direction: 'Editorial minimalist portfolio',
      ui_components_to_prioritize: ['Case Study Grid', 'Inquiry Form'],
    },
    concepts: [1, 2, 3, 4, 5].map((n) => ({
      concept_id: `concept_${n}`,
      batch_number: 1,
      name: `Concept Theme ${n}`,
      fit_reason: `Fits portfolio direction ${n}`,
      layout_blueprint: ['Hero', 'Projects', 'Contact'],
      color_palette: {
        primary_hex: `#${n}12233`,
        secondary_hex: '#EAEAEA',
        accent_hex: '#CC5500',
        background_hex: '#FFFFFF',
        text_hex: '#111111',
        mood_explanation: 'Clean mood',
      },
      typography: {
        heading_font: 'Playfair Display',
        body_font: 'Inter',
        pairing_rationale: 'Clear hierarchy',
      },
      style_tags: ['editorial', 'portfolio'],
      prompt_or_template_notes: `Notes ${n}`,
      image_status: 'generated',
      image_url: `/api/projects/proj_test_1/designs/concept_${n}/image`,
      is_saved: n === 1,
      is_user_edited: false,
    })),
  },
  project_brief: {
    project_id: 'proj_test_1',
    report_version: 2,
    executive_overview: 'Portfolio website with contact form in 4 weeks.',
    project_type_and_goal: 'Creative Portfolio Website',
    confirmed_scope_highlights: ['Contact form', '4-week launch'],
    key_unknowns_and_risks: ['Budget missing'],
    budget_and_timeline_status: 'Budget missing | Timeline: 4 weeks',
    recommended_next_steps: ['Confirm budget'],
    deliverables_summary: '2 deliverables',
    visual_direction_summary: '5 concepts',
    markdown_report: '# Brief',
  },
  comparison: {
    has_previous_analysis: true,
    clarity_score_before: 30,
    clarity_score_after: 52,
    clarity_score_delta: 22,
    added_requirements: ['Timeline: 4 weeks'],
    updated_requirements: [],
    resolved_unclear_items: ['Launch date'],
    newly_confirmed_deliverables: [],
    scope_changes: [
      {
        change_id: 'sc_1',
        change_type: 'clarified',
        area: 'timeline',
        summary: 'Client confirmed 4-week launch.',
      },
    ],
  },
}

test('mapBackendAnalysisToFrontendProject populates all 6 Frontend pages cleanly', () => {
  const mapped = mapBackendAnalysisToFrontendProject(SAMPLE_BACKEND_OUTPUT, {
    userId: 'guest',
    attachments: [{ id: 'f1', name: 'brief.txt' }],
  })

  assert.equal(mapped.projectId, 'proj_test_1')
  assert.equal(mapped.versionNumber, 2)
  assert.equal(mapped.attachments.length, 1)

  // Page 1: New Request
  assert.equal(mapped.analysis.confirmedInformation.length, 1)
  assert.equal(mapped.analysis.unclearInformation.length, 1)
  assert.equal(mapped.analysis.missingInformation.length, 1)
  assert.match(mapped.analysis.aiAnalysis.summary, /portfolio website/i)

  // Page 2: Clarity Hub
  assert.equal(mapped.clarityHub.projectClarity.score, 52)
  assert.equal(mapped.clarityHub.projectClarity.dimensions.length, 6)
  assert.equal(mapped.clarityHub.projectClarity.dimensions[0].label, 'Features')
  assert.equal(mapped.clarityHub.vagueWordDetection[0].term, 'modern')
  assert.equal(mapped.clarityHub.vagueWordDetection[0].sentence, 'modern portfolio website')
  assert.equal(mapped.clarityHub.vagueWordDetection[0].reason, 'Modern differs across styles.')
  assert.ok(mapped.clarityHub.evidenceTracking.length >= 2)
  assert.ok(
    !mapped.clarityHub.evidenceTracking.some((ev) =>
      String(ev.source || '').toLowerCase().includes('vague phrase')
    )
  )

  // Page 3: Visual Resources
  assert.equal(mapped.visualResources.moodboards.length, 5)
  assert.equal(
    mapped.visualResources.moodboards[0].imageUrl,
    '/api/projects/proj_test_1/designs/concept_1/image'
  )
  assert.equal(mapped.visualResources.moodboards[0].isSaved, true)
  assert.ok(mapped.visualResources.visualSuggestions.length >= 1)
  assert.ok(mapped.visualResources.designRecommendations.length >= 3)

  // Page 4: Questions & Checklist
  assert.equal(mapped.questionsAndChecklist.clarificationQuestions.length, 1)
  assert.equal(mapped.questionsAndChecklist.deliverablesChecklist.length, 2)
  assert.equal(mapped.questionsAndChecklist.deliverablesChecklist[0].clientConfirmed, true)
  assert.equal(mapped.questionsAndChecklist.deliverablesChecklist[0].completed, false)
  assert.equal(mapped.questionsAndChecklist.deliverablesChecklist[1].completed, true)
  assert.equal(mapped.questionsAndChecklist.completionStatus.percentage, 50)

  // Page 5: Project Brief
  assert.equal(mapped.projectBrief.projectOverview.projectType, 'Creative Portfolio Website')
  assert.equal(mapped.projectBrief.timeline.projectDeadline, '4 weeks')
  assert.equal(mapped.projectBrief.questionsForClient.length, 1)
})

test('buildVisualResourcesFromDesignSuite handles Show More batches cleanly', () => {
  const updatedSuite = {
    ...SAMPLE_BACKEND_OUTPUT.design,
    concepts: [
      ...SAMPLE_BACKEND_OUTPUT.design.concepts,
      {
        ...SAMPLE_BACKEND_OUTPUT.design.concepts[0],
        concept_id: 'concept_6',
        batch_number: 2,
        name: 'Batch 2 Theme 6',
      },
    ],
  }
  const visuals = buildVisualResourcesFromDesignSuite(updatedSuite)
  assert.equal(visuals.moodboards.length, 6)
  assert.equal(visuals.moodboards[5].batchNumber, 2)
})

test('buildMessageWithAttachments appends readable attachment text cleanly', () => {
  const combined = buildMessageWithAttachments('Need a dental website.', [
    { name: 'notes.txt', contentText: 'Online booking and 2 locations.' },
    { name: 'photo.png', contentText: '' },
  ])
  assert.match(combined, /Need a dental website\./)
  assert.match(combined, /\[Attached file: notes\.txt\]/)
  assert.match(combined, /Online booking and 2 locations\./)
  assert.doesNotMatch(combined, /photo\.png/)
})

test('analyzeRequest resolves early on Stage 1 and streams remaining stages in background', async () => {
  const origWindow = globalThis.window
  const origFetch = globalThis.fetch
  globalThis.window = {
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
  }

  let pollCount = 0
  globalThis.fetch = async (url, init = {}) => {
    const path = String(url)
    if (path.endsWith('/api/jobs/analyze') && init.method === 'POST') {
      return new Response(
        JSON.stringify({
          job_id: 'job_prog_1',
          project_id: 'proj_test_1',
          status: 'queued',
          stage: 'Queued',
          ready_stages: [],
          pending_pages: ['new_request', 'clarity_hub', 'visual_resources', 'questions_checklist', 'project_brief'],
        }),
        { status: 202 }
      )
    }

    if (path.endsWith('/api/jobs/job_prog_1')) {
      pollCount += 1
      if (pollCount === 1) {
        return new Response(
          JSON.stringify({
            job_id: 'job_prog_1',
            project_id: 'proj_test_1',
            status: 'running',
            stage: 'New Request ready',
            stage_key: 'new_request',
            ready_stages: ['new_request'],
            pending_pages: ['clarity_hub', 'visual_resources', 'questions_checklist', 'project_brief'],
            partial_result: {
              ...SAMPLE_BACKEND_OUTPUT,
              design: null,
              project_brief: null,
              deliverables: [],
              clarification_questions: [],
            },
            updated_at: 't1',
          }),
          { status: 200 }
        )
      }
      if (pollCount === 2) {
        return new Response(
          JSON.stringify({
            job_id: 'job_prog_1',
            project_id: 'proj_test_1',
            status: 'running',
            stage: 'Generated preview 2 of 5',
            stage_key: 'design_images',
            ready_stages: ['new_request', 'clarity_hub', 'visual_resources', 'questions_checklist', 'project_brief'],
            pending_pages: ['design_images'],
            image_progress: { completed: 2, total: 5 },
            partial_result: SAMPLE_BACKEND_OUTPUT,
            updated_at: 't2',
          }),
          { status: 200 }
        )
      }
      return new Response(
        JSON.stringify({
          job_id: 'job_prog_1',
          project_id: 'proj_test_1',
          status: 'completed',
          stage: 'Completed',
          stage_key: 'completed',
          ready_stages: ['new_request', 'clarity_hub', 'visual_resources', 'questions_checklist', 'project_brief'],
          pending_pages: [],
          image_progress: { completed: 5, total: 5 },
          result: SAMPLE_BACKEND_OUTPUT,
          updated_at: 't3',
        }),
        { status: 200 }
      )
    }

    throw new Error(`Unexpected fetch URL: ${path}`)
  }

  try {
    const progressEvents = []
    let completedResolve
    const completedDone = new Promise((resolve) => {
      completedResolve = resolve
    })

    const earlyResult = await clarivioBackendAdapters.aiAgent.analyzeRequest(
      {
        projectId: 'proj_test_1',
        userId: 'guest',
        originalClientMessage: 'We want a modern portfolio website.',
      },
      {
        resolveOnStage: 'new_request',
        onProgress: (mappedProject, jobMeta) => {
          progressEvents.push({ mappedProject, jobMeta })
          if (jobMeta.status === 'completed') {
            completedResolve()
          }
        },
      }
    )

    // Resolves cleanly at Poll 1 BEFORE Poll 2/3 happen!
    assert.equal(pollCount, 1)
    assert.equal(earlyResult.analysis.confirmedInformation.length, 1)
    assert.equal(earlyResult.visualResources.moodboards.length, 0)

    // Background polling continues to Poll 2 and Poll 3 (completed)
    await completedDone
    assert.equal(pollCount, 3)
    const imageUpdate = progressEvents.find((e) => e.jobMeta.stageKey === 'design_images')
    assert.deepEqual(imageUpdate.jobMeta.imageProgress, { completed: 2, total: 5 })
    const completedUpdate = progressEvents.at(-1)
    assert.equal(completedUpdate.jobMeta.status, 'completed')
    assert.equal(completedUpdate.mappedProject.visualResources.moodboards.length, 5)
  } finally {
    globalThis.window = origWindow
    globalThis.fetch = origFetch
  }
})

test('maps clean titles, crisp card descriptions, palette swatches, and removes UI model jargon', () => {
  const mapped = mapBackendAnalysisToFrontendProject(
    {
      ...SAMPLE_BACKEND_OUTPUT,
      project_title: 'Hi, I need a website...',
    },
    {
      userId: 'guest',
      projectTitle: 'We need a website...',
    }
  )

  assert.equal(mapped.projectTitle, 'Creative Portfolio Website')
  assert.equal(mapped.projectBrief.projectOverview.projectTitle, 'Creative Portfolio Website')
  assert.doesNotMatch(JSON.stringify(mapped.analysis.aiAnalysis), /qwen/i)
  assert.doesNotMatch(mapped.projectBrief.designDirection.colourPreferences, /AI Recommended/i)
  assert.ok(mapped.visualResources.colorPaletteTokens.length >= 4)
  assert.ok(mapped.visualResources.typographySpec.headingFont)
  assert.doesNotMatch(mapped.visualResources.moodboards[0].description, /Colors:|Fonts:|Layout:/)
  assert.equal(mapped.questionsAndChecklist.recommendations.length, 1)
  assert.ok(Array.isArray(mapped.clarityHub.contradictions))
})

test('analyzeRequest resolves immediately when 202 payload includes instant Stage 1 snapshot', async () => {
  const origWindow = globalThis.window
  const origFetch = globalThis.fetch
  globalThis.window = {
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
  }

  let pollCount = 0
  globalThis.fetch = async (url, init = {}) => {
    const path = String(url)
    if (path.endsWith('/api/jobs/analyze') && init.method === 'POST') {
      return new Response(
        JSON.stringify({
          job_id: 'job_instant_1',
          project_id: 'proj_test_1',
          status: 'queued',
          stage: 'Initial intake ready',
          stage_key: 'new_request',
          ready_stages: ['new_request'],
          pending_pages: ['clarity_hub', 'questions_checklist', 'visual_resources', 'project_brief'],
          partial_result: {
            ...SAMPLE_BACKEND_OUTPUT,
            design: null,
            project_brief: null,
          },
        }),
        { status: 202 }
      )
    }
    if (path.endsWith('/api/jobs/job_instant_1')) {
      pollCount += 1
      return new Response(
        JSON.stringify({
          job_id: 'job_instant_1',
          project_id: 'proj_test_1',
          status: 'completed',
          stage: 'Completed',
          stage_key: 'completed',
          ready_stages: ['new_request', 'clarity_hub', 'visual_resources', 'questions_checklist', 'project_brief'],
          pending_pages: [],
          result: SAMPLE_BACKEND_OUTPUT,
          updated_at: 't2',
        }),
        { status: 200 }
      )
    }
    throw new Error(`Unexpected fetch URL: ${path}`)
  }

  try {
    let completedResolve
    const completedDone = new Promise((resolve) => {
      completedResolve = resolve
    })
    const immediate = await clarivioBackendAdapters.aiAgent.analyzeRequest(
      {
        projectId: 'proj_test_1',
        userId: 'guest',
        originalClientMessage: 'We want a modern portfolio website.',
      },
      {
        resolveOnStage: 'new_request',
        onProgress: (_proj, meta) => {
          if (meta.status === 'completed') completedResolve()
        },
      }
    )
    // Resolved synchronously off the 202 response BEFORE any poll happened!
    assert.equal(pollCount, 0)
    assert.equal(immediate.analysis.confirmedInformation.length, 1)

    await completedDone
    assert.equal(pollCount, 1)
  } finally {
    globalThis.window = origWindow
    globalThis.fetch = origFetch
  }
})

test('mapDesignConceptsToVisualCards preserves rankings, categories, thumbnails, and preview specs', () => {
  const mapped = mapDesignConceptsToVisualCards([
    {
      concept_id: 'concept_1',
      name: 'Luxury Cafe Editorial',
      fit_reason: 'Matches coffee menu and table booking needs.',
      why_it_suits: 'Highlights seasonal pastries above the fold.',
      design_category: 'Cafe / Restaurant',
      layout_architecture: 'Split Hero + Reservation Bar',
      visual_style_summary: 'Luxury Editorial',
      relevance_rank: 1,
      relevance_score: 96,
      thumbnail_url: '/api/projects/p1/designs/concept_1/image?variant=thumb',
      image_url: '/api/projects/p1/designs/concept_1/image',
      image_status: 'generated',
      image_source: 'curated_template',
      is_curated_template: true,
      preview_spec: {
        heroLayout: 'split_editorial',
        headline: 'Crafted Cafe & Roastery',
        navLinks: ['Menu', 'Reservations', 'Gallery'],
        cards: [{ title: 'Signature Menu', subtitle: 'Single-origin espresso', badge: 'Featured' }],
      },
      color_palette: { primary_hex: '#5D4037', accent_hex: '#C87D55' },
      typography: { heading_font: 'Cormorant Garamond', body_font: 'Inter' },
      style_tags: ['warm', 'editorial'],
      prompt_or_template_notes: 'Editorial cafe storefront.',
    },
  ])

  assert.equal(mapped.length, 1)
  assert.equal(mapped[0].relevanceRank, 1)
  assert.equal(mapped[0].designCategory, 'Cafe / Restaurant')
  assert.equal(mapped[0].layoutArchitecture, 'Split Hero + Reservation Bar')
  assert.equal(mapped[0].visualStyleSummary, 'Luxury Editorial')
  assert.equal(mapped[0].whyItSuits, 'Highlights seasonal pastries above the fold.')
  assert.equal(mapped[0].thumbnailUrl, '/api/projects/p1/designs/concept_1/image?variant=thumb')
  assert.equal(mapped[0].imageUrl, '/api/projects/p1/designs/concept_1/image')
  assert.equal(mapped[0].previewSpec.heroLayout, 'split_editorial')
})

test('clarivioSettingsApi sends authenticated preferences and masked integration payloads safely', async () => {
  const calls = []
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  globalThis.window = {
    setTimeout: globalThis.setTimeout.bind(globalThis),
    clearTimeout: globalThis.clearTimeout.bind(globalThis),
  }
  globalThis.fetch = async (url, opts) => {
    calls.push({ url, method: opts?.method || 'GET', body: opts?.body ? JSON.parse(opts.body) : null })
    return new Response(
      JSON.stringify({ status: 'ok', integrations: { apiProviders: [], oauthApps: [] } }),
      { status: 200 }
    )
  }

  try {
    await clarivioSettingsApi.savePreferences('usr_1', {
      ai: { responseStyle: 'Creative', creativityLevel: 0.6 },
      appearance: { themeMode: 'system', accentColor: '#1f3a5f' },
    })
    await clarivioSettingsApi.connectIntegration('usr_1', 'nvidia', 'nvapi_test_key_1234')
    await clarivioSettingsApi.clearTemporaryFiles('usr_1')

    assert.equal(calls.length, 3)
    assert.equal(calls[0].url, '/api/users/usr_1/preferences')
    assert.equal(calls[0].method, 'PUT')
    assert.equal(calls[0].body.appearance.themeMode, 'system')
    assert.equal(calls[1].url, '/api/users/usr_1/integrations/nvidia/connect')
    assert.equal(calls[2].url, '/api/users/usr_1/storage/clear-temp')
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('mapBackendAnalysisToFrontendProject computes clear + missing percentages summing to 100', () => {
  const mapped14 = mapBackendAnalysisToFrontendProject({
    ...SAMPLE_BACKEND_OUTPUT,
    clarity: {
      overall_score: 14,
      overall_level: 'missing',
      dimensions: [
        { dimension: 'features', score: 35, level: 'partial', confirmed_facts: ['Portfolio grid'], gaps: [], evidence: [] },
        { dimension: 'budget', score: 0, level: 'missing', confirmed_facts: [], gaps: ['Budget not specified'], evidence: [] },
      ],
    },
  })

  const clarity = mapped14.clarityHub.projectClarity
  assert.equal(clarity.score, 14)
  assert.equal(clarity.clearPercentage, 14)
  assert.equal(clarity.missingPercentage, 86)
  assert.equal(clarity.clearPercentage + clarity.missingPercentage, 100)
  assert.equal(clarity.statusLabel, 'Low Clarity')
  assert.match(clarity.summary, /Low Clarity: 14% Information Clear · 86% Information Missing/)

  assert.equal(clarity.dimensions[0].clearPercentage, 35)
  assert.equal(clarity.dimensions[0].missingPercentage, 65)
  assert.equal(clarity.dimensions[0].statusLabel, 'Moderate Clarity')
  assert.equal(clarity.dimensions[1].clearPercentage, 0)
  assert.equal(clarity.dimensions[1].missingPercentage, 100)
  assert.equal(clarity.dimensions[1].statusLabel, 'Low Clarity')
})

test('mapBackendAnalysisToFrontendProject preserves sectionTimestamps and custom brief edits', () => {
  const mapped = mapBackendAnalysisToFrontendProject({
    ...SAMPLE_BACKEND_OUTPUT,
    section_timestamps: {
      summary: '2026-12-13T10:00:00Z',
      questions: '2026-12-13T10:05:00Z',
    },
    custom_brief: {
      projectOverview: {
        projectTitle: 'Custom Edited Portfolio',
        projectType: 'Studio Portfolio',
        projectDescription: 'Manually refined executive brief.',
        requirementsSummary: 'Portfolio Grid',
      },
    },
  })

  assert.equal(mapped.sectionTimestamps.summary, '2026-12-13T10:00:00Z')
  assert.equal(mapped.sectionTimestamps.questions, '2026-12-13T10:05:00Z')
  assert.equal(mapped.hasCustomBrief, true)
  assert.equal(mapped.projectBrief.projectOverview.projectTitle, 'Custom Edited Portfolio')
})

test('clarivioBackendAdapters.aiAgent.refreshSection and reanalyzeProject call backend endpoints', async () => {
  const calls = []
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  globalThis.window = {
    setTimeout: globalThis.setTimeout.bind(globalThis),
    clearTimeout: globalThis.clearTimeout.bind(globalThis),
  }
  globalThis.fetch = async (url, opts) => {
    const body = opts?.body ? JSON.parse(opts.body) : null
    calls.push({ url, method: opts?.method || 'GET', body })
    if (url.includes('/refresh-section')) {
      return new Response(
        JSON.stringify({
          ...SAMPLE_BACKEND_OUTPUT,
          section_timestamps: { questions: '2026-12-13T11:00:00Z' },
        }),
        { status: 200 }
      )
    }
    if (url.includes('/api/jobs/reanalyze')) {
      return new Response(
        JSON.stringify({ job_id: 'job_re_1', status: 'queued' }),
        { status: 202 }
      )
    }
    return new Response(
      JSON.stringify({
        job_id: 'job_re_1',
        status: 'completed',
        stage: 'Completed',
        result: { ...SAMPLE_BACKEND_OUTPUT, analysis_version: 3 },
      }),
      { status: 200 }
    )
  }

  try {
    const refreshed = await clarivioBackendAdapters.aiAgent.refreshSection(
      { projectId: 'proj_test_1', userId: 'usr_1' },
      'questions'
    )
    assert.equal(refreshed.sectionTimestamps.questions, '2026-12-13T11:00:00Z')
    assert.equal(calls[0].url, '/api/projects/proj_test_1/refresh-section')
    assert.equal(calls[0].body.section, 'questions')
    assert.equal(calls[0].body.preserve_user_edits, true)

    const reanalyzed = await clarivioBackendAdapters.aiAgent.reanalyzeProject({
      projectId: 'proj_test_1',
      userId: 'usr_1',
    })
    assert.equal(reanalyzed.versionNumber, 3)
    assert.equal(calls[1].url, '/api/jobs/reanalyze')
    assert.equal(calls[1].body.project_id, 'proj_test_1')
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('clarivioBackendAdapters.auth persists bearer token, attaches header on requests, and clears on logout', async () => {
  const calls = []
  const storage = new Map()
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  globalThis.window = {
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
    localStorage: {
      getItem: (k) => (storage.has(k) ? storage.get(k) : null),
      setItem: (k, v) => storage.set(k, String(v)),
      removeItem: (k) => storage.delete(k),
    },
  }
  globalThis.fetch = async (url, init = {}) => {
    calls.push({ url, headers: init.headers || {} })
    if (String(url).endsWith('/api/auth/login')) {
      return new Response(
        JSON.stringify({
          userId: 'usr_sec_1',
          fullName: 'Priya',
          sessionToken: 'clv_ses-123.secret.sig',
        }),
        { status: 200 }
      )
    }
    if (String(url).endsWith('/api/auth/logout')) {
      return new Response(JSON.stringify({ status: 'ok' }), { status: 200 })
    }
    return new Response(JSON.stringify([]), { status: 200 })
  }

  try {
    await clarivioBackendAdapters.auth.login({
      email: 'priya@clarivio.dev',
      password: 'password123',
    })
    assert.equal(storage.get('clarivio_session_token'), 'clv_ses-123.secret.sig')

    await clarivioBackendAdapters.projects.list('usr_sec_1')
    assert.equal(
      calls[1].headers.Authorization,
      'Bearer clv_ses-123.secret.sig'
    )

    await clarivioBackendAdapters.auth.logout()
    assert.equal(calls[2].headers.Authorization, 'Bearer clv_ses-123.secret.sig')
    assert.equal(storage.has('clarivio_session_token'), false)
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('clarivioBackendAdapters.aiAgent.sendFollowUp forwards prior message_history and projects.remove deletes cleanly', async () => {
  const calls = []
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  globalThis.window = {
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
  }
  globalThis.fetch = async (url, init = {}) => {
    calls.push({
      url: String(url),
      method: init.method || 'GET',
      body: init.body ? JSON.parse(init.body) : null,
    })
    if (String(url).endsWith('/api/jobs/analyze')) {
      return new Response(
        JSON.stringify({
          job_id: 'job_followup_1',
          status: 'completed',
          result: {
            ...SAMPLE_BACKEND_OUTPUT,
            analysis_version: 3,
            message_history: [
              { message_id: 'msg_1', sender: 'client', text: 'First client message.' },
              { message_id: 'msg_2', sender: 'client', text: 'Added dark mode requirement.' },
            ],
          },
        }),
        { status: 200 }
      )
    }
    return new Response(JSON.stringify({ status: 'deleted', project_id: 'proj_test_1' }), {
      status: 200,
    })
  }

  try {
    const project = {
      projectId: 'proj_test_1',
      userId: 'usr_1',
      projectTitle: 'Studio Portfolio',
      originalClientMessage: 'First client message.',
      createdAt: '2026-12-01T00:00:00.000Z',
    }
    const updated = await clarivioBackendAdapters.aiAgent.sendFollowUp(
      project,
      'Added dark mode requirement.'
    )
    assert.equal(updated.versionNumber, 3)
    assert.equal(calls[0].url, '/api/jobs/analyze')
    assert.equal(calls[0].body.new_message, 'Added dark mode requirement.')
    assert.equal(calls[0].body.message_history[0].text, 'First client message.')

    const delRes = await clarivioBackendAdapters.projects.remove('usr_1', 'proj_test_1')
    assert.equal(delRes.status, 'deleted')
    assert.equal(calls[1].method, 'DELETE')
    assert.equal(calls[1].url, '/api/users/usr_1/projects/proj_test_1')
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('clarivioBackendAdapters.auth preserves credentialToken across logout and forwards on login until account deletion', async () => {
  const calls = []
  const sessionStore = new Map()
  const localStore = new Map()
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  const makeStorage = (map) => ({
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  })
  globalThis.window = {
    sessionStorage: makeStorage(sessionStore),
    localStorage: makeStorage(localStore),
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
  }
  globalThis.fetch = async (url, init = {}) => {
    const body = init.body ? JSON.parse(init.body) : null
    calls.push({ url: String(url), method: init.method || 'GET', body })
    if (String(url).endsWith('/api/auth/signup')) {
      return new Response(
        JSON.stringify({
          userId: 'usr_99',
          fullName: 'Meera Nair',
          username: 'meera',
          email: 'meera@clarivio.test',
          sessionToken: 'clv_ses-1.p.s',
          credentialToken: 'clv_acct_1.signedpayload.sig1',
        }),
        { status: 200 }
      )
    }
    if (String(url).endsWith('/api/auth/login')) {
      return new Response(
        JSON.stringify({
          userId: 'usr_99',
          fullName: 'Meera Nair',
          username: 'meera',
          email: 'meera@clarivio.test',
          sessionToken: 'clv_ses-2.p.s',
          credentialToken: 'clv_acct_1.signedpayload.sig1',
        }),
        { status: 200 }
      )
    }
    return new Response(JSON.stringify({ status: 'ok' }), { status: 200 })
  }

  try {
    const created = await clarivioBackendAdapters.auth.signUp({
      fullName: 'Meera Nair',
      username: 'meera',
      email: 'Meera@Clarivio.test',
      password: 'Password123!',
    })
    assert.equal(created.userId, 'usr_99')
    assert.equal('credentialToken' in created, false)
    assert.equal(localStore.has('clarivio_account_tokens'), true)

    await clarivioBackendAdapters.auth.logout()
    assert.equal(sessionStore.has('clarivio_session_token'), false)
    assert.equal(localStore.has('clarivio_account_tokens'), true)

    const loggedIn = await clarivioBackendAdapters.auth.login({
      email: 'MEERA@clarivio.test',
      password: 'Password123!',
    })
    assert.equal(loggedIn.userId, 'usr_99')
    const loginCall = calls.find((c) => c.url.endsWith('/api/auth/login'))
    assert.equal(loginCall.body.credentialToken, 'clv_acct_1.signedpayload.sig1')

    await clarivioSettingsApi.deleteAccount('usr_99', 'Password123!')
    const remainingMap = JSON.parse(localStore.get('clarivio_account_tokens') || '{}')
    assert.deepEqual(remainingMap, {})
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('runBackgroundJob forwards saved ai_preferences, resolves client_driven text immediately, and streams images after', async () => {
  const calls = []
  const sessionStore = new Map()
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  const makeStorage = (map) => ({
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  })
  globalThis.window = {
    sessionStorage: makeStorage(sessionStore),
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
  }

  let retryCalled = false
  globalThis.fetch = async (url, init = {}) => {
    const body = init.body ? JSON.parse(init.body) : null
    calls.push({ url: String(url), method: init.method || 'GET', body })

    if (String(url).includes('/preferences')) {
      return new Response(
        JSON.stringify({
          ai: { responseStyle: 'Creative', creativityLevel: 0.8 },
        }),
        { status: 200 }
      )
    }
    if (String(url).endsWith('/api/jobs/analyze')) {
      return new Response(
        JSON.stringify({
          job_id: 'job_cd_1',
          project_id: 'proj_cd_1',
          status: 'queued',
          execution_mode: 'client_driven',
          stream_images: true,
          followup_endpoint: '/api/analyze',
          followup_payload: {
            project_id: 'proj_cd_1',
            new_message: 'Property listing site',
            generate_images: false,
            ai_preferences: body?.ai_preferences,
          },
          stage_key: 'new_request',
          ready_stages: ['new_request'],
          partial_result: {
            ...SAMPLE_BACKEND_OUTPUT,
            project_id: 'proj_cd_1',
            project_brief: null,
          },
        }),
        { status: 202 }
      )
    }
    if (String(url).endsWith('/api/analyze')) {
      return new Response(
        JSON.stringify({
          ...SAMPLE_BACKEND_OUTPUT,
          project_id: 'proj_cd_1',
          design: {
            ...SAMPLE_BACKEND_OUTPUT.design,
            concepts: [
              {
                ...SAMPLE_BACKEND_OUTPUT.design.concepts[0],
                concept_id: 'concept_1',
                is_curated_template: true,
                image_status: 'generated',
              },
            ],
          },
        }),
        { status: 200 }
      )
    }
    if (String(url).includes('/designs/concept_1/retry-image')) {
      retryCalled = true
      return new Response(
        JSON.stringify({
          concept: {
            ...SAMPLE_BACKEND_OUTPUT.design.concepts[0],
            concept_id: 'concept_1',
            is_curated_template: false,
            image_source: 'ai_generated',
            image_status: 'generated',
            image_url: '/api/projects/proj_cd_1/designs/concept_1/image?source=ai',
          },
        }),
        { status: 200 }
      )
    }
    return new Response('{}', { status: 200 })
  }

  try {
    await clarivioSettingsApi.savePreferences('usr_cd', {
      ai: { responseStyle: 'Creative', creativityLevel: 0.8 },
    })
    const progressEvents = []
    const resolved = await clarivioBackendAdapters.aiAgent.analyzeRequest(
      {
        projectId: 'proj_cd_1',
        userId: 'usr_cd',
        originalClientMessage: 'Property listing site',
        attachments: [],
      },
      {
        resolveOnStage: 'new_request',
        onProgress: (proj, meta) => progressEvents.push({ proj, meta }),
      }
    )
    assert.equal(resolved.projectId, 'proj_cd_1')
    const jobSubmit = calls.find((c) => c.url.endsWith('/api/jobs/analyze'))
    assert.equal(jobSubmit.body.ai_preferences.responseStyle, 'Creative')
    assert.equal(jobSubmit.body.ai_preferences.creativityLevel, 0.8)

    // Allow background image stream microtask to settle
    await new Promise((r) => setTimeout(r, 40))
    assert.equal(retryCalled, true)
    assert.equal(progressEvents.some((ev) => ev.meta.stageKey === 'completed'), true)
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('runBackgroundJob concurrent image workers merge every concept without clobbering sibling concepts', async () => {
  const sessionStore = new Map()
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  const makeStorage = (map) => ({
    getItem: (k) => (map.has(k) ? map.get(k) : null),
    setItem: (k, v) => map.set(k, String(v)),
    removeItem: (k) => map.delete(k),
  })
  globalThis.window = {
    sessionStorage: makeStorage(sessionStore),
    setTimeout: globalThis.setTimeout,
    clearTimeout: globalThis.clearTimeout,
  }

  const baseConcepts = [1, 2, 3, 4, 5].map((i) => ({
    ...SAMPLE_BACKEND_OUTPUT.design.concepts[0],
    concept_id: `concept_${i}`,
    name: `Concept ${i}`,
    is_curated_template: true,
    image_source: 'curated_template',
    image_status: 'generated',
  }))

  globalThis.fetch = async (url) => {
    if (String(url).endsWith('/api/jobs/analyze')) {
      return new Response(
        JSON.stringify({
          job_id: 'job_race_1',
          project_id: 'proj_race_1',
          status: 'queued',
          execution_mode: 'client_driven',
          stream_images: true,
          followup_endpoint: '/api/analyze',
          followup_payload: { project_id: 'proj_race_1', generate_images: false },
          stage_key: 'new_request',
          ready_stages: ['new_request'],
          partial_result: { ...SAMPLE_BACKEND_OUTPUT, project_id: 'proj_race_1' },
        }),
        { status: 202 }
      )
    }
    if (String(url).endsWith('/api/analyze')) {
      return new Response(
        JSON.stringify({
          ...SAMPLE_BACKEND_OUTPUT,
          project_id: 'proj_race_1',
          design: { ...SAMPLE_BACKEND_OUTPUT.design, concepts: baseConcepts },
        }),
        { status: 200 }
      )
    }
    const m = String(url).match(/\/designs\/(concept_\d+)\/retry-image/)
    if (m) {
      const cid = m[1]
      // Intentionally delay concept_2 slower than concept_1 & return a stale design_suite
      if (cid === 'concept_2') await new Promise((r) => setTimeout(r, 25))
      const updatedConcept = {
        ...baseConcepts[0],
        concept_id: cid,
        name: `Updated ${cid}`,
        is_curated_template: false,
        image_source: 'ai_generated',
        image_status: 'generated',
        image_data_url: `data:image/png;base64,${cid}`,
      }
      return new Response(
        JSON.stringify({
          concept: updatedConcept,
          // Stale design_suite has only this 1 concept updated while siblings are still curated_template
          design_suite: {
            ...SAMPLE_BACKEND_OUTPUT.design,
            concepts: baseConcepts.map((c) => (c.concept_id === cid ? updatedConcept : c)),
          },
        }),
        { status: 200 }
      )
    }
    return new Response('{}', { status: 200 })
  }

  try {
    let latestProj = null
    await clarivioBackendAdapters.aiAgent.analyzeRequest(
      {
        projectId: 'proj_race_1',
        userId: 'usr_race',
        originalClientMessage: 'Jewellery shop',
        attachments: [],
      },
      {
        resolveOnStage: 'new_request',
        onProgress: (proj) => {
          if (proj) latestProj = proj
        },
      }
    )
    await new Promise((r) => setTimeout(r, 90))
    const moods = latestProj?.visualResources?.moodboards || []
    assert.equal(moods.length, 5)
    assert.equal(
      moods.every((m) => m.isCuratedTemplate === false && m.imageSource === 'ai_generated'),
      true
    )
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})

test('runBackgroundJob with resolveOnStage=project_brief suppresses premature new_request echo snapshot', async () => {
  const origFetch = globalThis.fetch
  const origWindow = globalThis.window
  const storageMap = new Map()
  globalThis.window = {
    location: { origin: 'https://clarivio.vercel.app' },
    localStorage: {
      getItem: (k) => (storageMap.has(k) ? storageMap.get(k) : null),
      setItem: (k, v) => storageMap.set(k, String(v)),
      removeItem: (k) => storageMap.delete(k),
    },
    sessionStorage: {
      getItem: (k) => (storageMap.has(k) ? storageMap.get(k) : null),
      setItem: (k, v) => storageMap.set(k, String(v)),
      removeItem: (k) => storageMap.delete(k),
    },
  }

  globalThis.fetch = async (url) => {
    const urlStr = String(url)
    if (urlStr.endsWith('/api/jobs/analyze')) {
      return new Response(
        JSON.stringify({
          job_id: 'job_stable_1',
          project_id: 'proj_test_1',
          status: 'queued',
          execution_mode: 'client_driven',
          stream_images: false,
          followup_endpoint: '/api/analyze',
          followup_payload: { new_message: 'Need a site', project_id: 'proj_test_1' },
          stage_key: 'new_request',
          ready_stages: ['new_request'],
          partial_result: {
            project_id: 'proj_test_1',
            project_title: 'Custom Digital Website',
            summary: 'Custom Digital Website: Need a site',
          },
        }),
        { status: 202 }
      )
    }
    if (urlStr.endsWith('/api/analyze')) {
      return new Response(JSON.stringify(SAMPLE_BACKEND_OUTPUT), { status: 200 })
    }
    return new Response('{}', { status: 200 })
  }

  try {
    const emittedProjects = []
    const resolved = await clarivioBackendAdapters.aiAgent.analyzeRequest(
      {
        projectId: 'proj_test_1',
        userId: 'usr_stable',
        originalClientMessage: 'Need a site',
        attachments: [],
      },
      {
        resolveOnStage: 'project_brief',
        onProgress: (proj) => {
          emittedProjects.push(proj)
        },
      }
    )
    assert.equal(emittedProjects[0], null)
    assert.equal(emittedProjects.some((p) => p && p.projectTitle === 'Custom Digital Website'), false)
    assert.equal(resolved.projectTitle, 'Creative Portfolio Website')
  } finally {
    globalThis.fetch = origFetch
    globalThis.window = origWindow
  }
})





