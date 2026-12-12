import { useState } from 'react'
import { CheckIcon, CopyIcon } from '../components/icons/Icons'
import { WorkflowFooter } from '../components/layout/WorkflowFooter'
import {
  downloadProjectBriefPdf,
  formatBriefAsPlainText,
  formatDateLabel,
} from '../utils/pdfExport'

function displayText(value) {
  const cleaned = typeof value === 'string' ? value.trim() : ''
  return cleaned || 'Not Specified'
}

function displayList(items) {
  if (!Array.isArray(items)) return ['Not Specified']
  const cleaned = items.map((item) => String(item).trim()).filter(Boolean)
  return cleaned.length > 0 ? cleaned : ['Not Specified']
}

function BriefRow({ label, value }) {
  return (
    <div>
      <dt className="text-xs font-medium tracking-wide text-ink-subtle uppercase">
        {label}
      </dt>
      <dd className="mt-1 text-sm leading-relaxed text-ink">
        {displayText(value)}
      </dd>
    </div>
  )
}

function BriefList({ label, items }) {
  const list = displayList(items)
  return (
    <div>
      <dt className="text-xs font-medium tracking-wide text-ink-subtle uppercase">
        {label}
      </dt>
      <dd className="mt-1.5">
        <ul className="space-y-1.5 text-sm leading-relaxed text-ink">
          {list.map((entry, idx) => (
            <li key={idx} className="flex items-start gap-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-burgundy" />
              <span>{entry}</span>
            </li>
          ))}
        </ul>
      </dd>
    </div>
  )
}

export function ProjectBriefPage({
  project,
  onSaveBrief,
  onPrevious,
  onGoToDashboard,
}) {
  const [copied, setCopied] = useState(false)
  const [isEditing, setIsEditing] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [saveError, setSaveError] = useState('')

  const brief = project?.projectBrief || {}
  const overview = brief.projectOverview || {}
  const outcomes = brief.expectedOutcomes || {}
  const design = brief.designDirection || {}
  const timeline = brief.timeline || {}
  const constraints = brief.constraintsAndNotes || {}

  const [draft, setDraft] = useState(() => ({
    projectTitle: overview.projectTitle || project?.projectTitle || '',
    projectType: overview.projectType || '',
    projectDescription: overview.projectDescription || '',
    requirementsSummary: overview.requirementsSummary || '',
    expectedResults: outcomes.expectedResults || '',
    projectObjectives: (outcomes.projectObjectives || []).join('\n'),
    expectedFunctionality: (outcomes.expectedFunctionality || []).join('\n'),
    confirmedVisualPreferences: design.confirmedVisualPreferences || '',
    colourPreferences: design.colourPreferences || '',
    typographyPreferences: design.typographyPreferences || '',
    designReferences: (design.designReferences || []).join('\n'),
    unconfirmedDesignPreferences: design.unconfirmedDesignPreferences || '',
    projectDeadline: timeline.projectDeadline || '',
    expectedDuration: timeline.expectedDuration || '',
    milestones: (timeline.milestones || []).join('\n'),
    deliverySchedule: timeline.deliverySchedule || '',
    questionsForClient: (brief.questionsForClient || []).join('\n'),
    missingResources: constraints.missingResources || '',
    unconfirmedRequirements: constraints.unconfirmedRequirements || '',
    projectLimitations: constraints.projectLimitations || '',
    importantDependencies: constraints.importantDependencies || '',
    itemsRequiringApproval: constraints.itemsRequiringApproval || '',
  }))

  if (!project) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center py-12">
        <div className="w-full max-w-xl rounded-2xl border border-line-strong/80 bg-offwhite p-8 text-center">
          <h1 className="font-display text-3xl font-semibold text-ink">
            Project Brief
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

  const splitLines = (text) =>
    text
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean)

  const handleStartEdit = () => {
    setDraft({
      projectTitle: overview.projectTitle || project.projectTitle || '',
      projectType: overview.projectType || '',
      projectDescription: overview.projectDescription || '',
      requirementsSummary: overview.requirementsSummary || '',
      expectedResults: outcomes.expectedResults || '',
      projectObjectives: (outcomes.projectObjectives || []).join('\n'),
      expectedFunctionality: (outcomes.expectedFunctionality || []).join('\n'),
      confirmedVisualPreferences: design.confirmedVisualPreferences || '',
      colourPreferences: design.colourPreferences || '',
      typographyPreferences: design.typographyPreferences || '',
      designReferences: (design.designReferences || []).join('\n'),
      unconfirmedDesignPreferences: design.unconfirmedDesignPreferences || '',
      projectDeadline: timeline.projectDeadline || '',
      expectedDuration: timeline.expectedDuration || '',
      milestones: (timeline.milestones || []).join('\n'),
      deliverySchedule: timeline.deliverySchedule || '',
      questionsForClient: (brief.questionsForClient || []).join('\n'),
      missingResources: constraints.missingResources || '',
      unconfirmedRequirements: constraints.unconfirmedRequirements || '',
      projectLimitations: constraints.projectLimitations || '',
      importantDependencies: constraints.importantDependencies || '',
      itemsRequiringApproval: constraints.itemsRequiringApproval || '',
    })
    setSaveError('')
    setIsEditing(true)
  }

  const handleSaveEdit = async (event) => {
    event.preventDefault()
    setSaveError('')
    setIsSaving(true)
    try {
      await onSaveBrief(project.projectId, {
        projectOverview: {
          projectTitle: draft.projectTitle.trim(),
          projectType: draft.projectType.trim(),
          projectDescription: draft.projectDescription.trim(),
          requirementsSummary: draft.requirementsSummary.trim(),
        },
        expectedOutcomes: {
          expectedResults: draft.expectedResults.trim(),
          projectObjectives: splitLines(draft.projectObjectives),
          expectedFunctionality: splitLines(draft.expectedFunctionality),
        },
        designDirection: {
          confirmedVisualPreferences: draft.confirmedVisualPreferences.trim(),
          colourPreferences: draft.colourPreferences.trim(),
          typographyPreferences: draft.typographyPreferences.trim(),
          designReferences: splitLines(draft.designReferences),
          unconfirmedDesignPreferences: draft.unconfirmedDesignPreferences.trim(),
        },
        timeline: {
          projectDeadline: draft.projectDeadline.trim(),
          expectedDuration: draft.expectedDuration.trim(),
          milestones: splitLines(draft.milestones),
          deliverySchedule: draft.deliverySchedule.trim(),
        },
        questionsForClient: splitLines(draft.questionsForClient),
        constraintsAndNotes: {
          missingResources: draft.missingResources.trim(),
          unconfirmedRequirements: draft.unconfirmedRequirements.trim(),
          projectLimitations: draft.projectLimitations.trim(),
          importantDependencies: draft.importantDependencies.trim(),
          itemsRequiringApproval: draft.itemsRequiringApproval.trim(),
        },
      })
      setIsEditing(false)
    } catch (err) {
      setSaveError(err?.message || 'Unable to save project brief.')
    } finally {
      setIsSaving(false)
    }
  }

  const handleCopyBrief = async () => {
    const formatted = formatBriefAsPlainText(project)
    try {
      await navigator.clipboard?.writeText(formatted)
    } catch {
      // Clipboard restrictions ignored
    }
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1800)
  }

  const handleDownloadPdf = () => {
    downloadProjectBriefPdf(project)
  }

  const updateField = (field) => (event) => {
    setDraft((prev) => ({ ...prev, [field]: event.target.value }))
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          Project Brief
        </h1>

        <div className="flex flex-wrap items-center gap-2.5">
          {!isEditing && (
            <button
              type="button"
              onClick={handleStartEdit}
              className="rounded-full border border-line-strong bg-offwhite px-5 py-2.5 text-sm font-medium text-ink transition-colors hover:border-burgundy-border hover:bg-champagne"
            >
              Edit Brief
            </button>
          )}

          <button
            type="button"
            onClick={handleCopyBrief}
            className="inline-flex items-center gap-2 rounded-full border border-burgundy-border bg-burgundy-soft px-5 py-2.5 text-sm font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast"
          >
            {copied ? (
              <>
                <CheckIcon className="h-4 w-4" />
                <span>Copied</span>
              </>
            ) : (
              <>
                <CopyIcon className="h-4 w-4" />
                <span>Copy Brief</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={handleDownloadPdf}
            className="inline-flex items-center gap-2 rounded-full bg-burgundy px-5 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
          >
            <span>Download PDF</span>
          </button>
        </div>
      </header>

      <article className="flex-1 rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_10px_30px_rgba(26,22,21,0.05)] sm:p-9">
        {isEditing ? (
          <form onSubmit={handleSaveEdit} className="space-y-6">
            {saveError && (
              <p
                role="alert"
                className="rounded-xl border border-burgundy-border bg-burgundy-soft px-4 py-2.5 text-xs text-burgundy"
              >
                {saveError}
              </p>
            )}

            {/* 2. Project Overview */}
            <fieldset className="space-y-4 border-b border-line pb-6">
              <legend className="font-serif text-xl font-medium text-ink">
                2. Project Overview
              </legend>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Project Title
                  </label>
                  <input
                    type="text"
                    value={draft.projectTitle}
                    onChange={updateField('projectTitle')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Project Type
                  </label>
                  <input
                    type="text"
                    value={draft.projectType}
                    onChange={updateField('projectType')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Project Description
                </label>
                <textarea
                  rows={2}
                  value={draft.projectDescription}
                  onChange={updateField('projectDescription')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Summary of Requirements
                </label>
                <textarea
                  rows={2}
                  value={draft.requirementsSummary}
                  onChange={updateField('requirementsSummary')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
            </fieldset>

            {/* 3. Expected Outcomes */}
            <fieldset className="space-y-4 border-b border-line pb-6">
              <legend className="font-serif text-xl font-medium text-ink">
                3. Expected Outcomes
              </legend>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Expected Results
                </label>
                <textarea
                  rows={2}
                  value={draft.expectedResults}
                  onChange={updateField('expectedResults')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Project Objectives (one per line)
                  </label>
                  <textarea
                    rows={3}
                    value={draft.projectObjectives}
                    onChange={updateField('projectObjectives')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Expected Functionality (one per line)
                  </label>
                  <textarea
                    rows={3}
                    value={draft.expectedFunctionality}
                    onChange={updateField('expectedFunctionality')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
              </div>
            </fieldset>

            {/* 4. Design Direction */}
            <fieldset className="space-y-4 border-b border-line pb-6">
              <legend className="font-serif text-xl font-medium text-ink">
                4. Design Direction
              </legend>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Confirmed Visual Preferences
                  </label>
                  <input
                    type="text"
                    value={draft.confirmedVisualPreferences}
                    onChange={updateField('confirmedVisualPreferences')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Colour Preferences
                  </label>
                  <input
                    type="text"
                    value={draft.colourPreferences}
                    onChange={updateField('colourPreferences')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Typography Preferences
                  </label>
                  <input
                    type="text"
                    value={draft.typographyPreferences}
                    onChange={updateField('typographyPreferences')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Unconfirmed Design Preferences
                  </label>
                  <input
                    type="text"
                    value={draft.unconfirmedDesignPreferences}
                    onChange={updateField('unconfirmedDesignPreferences')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Design References (one per line)
                </label>
                <textarea
                  rows={2}
                  value={draft.designReferences}
                  onChange={updateField('designReferences')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
            </fieldset>

            {/* 5. Timeline */}
            <fieldset className="space-y-4 border-b border-line pb-6">
              <legend className="font-serif text-xl font-medium text-ink">
                5. Timeline
              </legend>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Project Deadline
                  </label>
                  <input
                    type="text"
                    value={draft.projectDeadline}
                    onChange={updateField('projectDeadline')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Expected Duration
                  </label>
                  <input
                    type="text"
                    value={draft.expectedDuration}
                    onChange={updateField('expectedDuration')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Milestones (one per line)
                </label>
                <textarea
                  rows={2}
                  value={draft.milestones}
                  onChange={updateField('milestones')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Delivery Schedule
                </label>
                <input
                  type="text"
                  value={draft.deliverySchedule}
                  onChange={updateField('deliverySchedule')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
            </fieldset>

            {/* 6. Questions for Client */}
            <fieldset className="space-y-3 border-b border-line pb-6">
              <legend className="font-serif text-xl font-medium text-ink">
                6. Questions for Client
              </legend>
              <textarea
                rows={3}
                value={draft.questionsForClient}
                onChange={updateField('questionsForClient')}
                className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
              />
            </fieldset>

            {/* 7. Constraints & Notes */}
            <fieldset className="space-y-4">
              <legend className="font-serif text-xl font-medium text-ink">
                7. Constraints &amp; Notes
              </legend>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Missing Resources
                  </label>
                  <input
                    type="text"
                    value={draft.missingResources}
                    onChange={updateField('missingResources')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Unconfirmed Requirements
                  </label>
                  <input
                    type="text"
                    value={draft.unconfirmedRequirements}
                    onChange={updateField('unconfirmedRequirements')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Project Limitations
                  </label>
                  <input
                    type="text"
                    value={draft.projectLimitations}
                    onChange={updateField('projectLimitations')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                    Important Dependencies
                  </label>
                  <input
                    type="text"
                    value={draft.importantDependencies}
                    onChange={updateField('importantDependencies')}
                    className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                  />
                </div>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-ink-muted uppercase">
                  Items Requiring Client Approval
                </label>
                <input
                  type="text"
                  value={draft.itemsRequiringApproval}
                  onChange={updateField('itemsRequiringApproval')}
                  className="w-full rounded-xl border border-line-strong bg-cream-elevated px-3.5 py-2 text-sm text-ink focus:border-burgundy focus:outline-none"
                />
              </div>
            </fieldset>

            <div className="flex justify-end gap-2.5 border-t border-line pt-4">
              <button
                type="button"
                onClick={() => setIsEditing(false)}
                className="rounded-full border border-line-strong px-5 py-2 text-sm font-medium text-ink transition-colors hover:bg-champagne"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={isSaving}
                className="rounded-full bg-burgundy px-6 py-2 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover disabled:opacity-55"
              >
                {isSaving ? 'Saving...' : 'Save Brief'}
              </button>
            </div>
          </form>
        ) : (
          <div className="space-y-8">
            {/* 1. Client's Original Message */}
            <section>
              <h2 className="font-serif text-xl font-medium text-burgundy">
                1. Client&apos;s Original Message
              </h2>
              <p className="mt-3 whitespace-pre-wrap rounded-xl border border-line bg-cream-elevated px-4 py-3.5 text-sm leading-relaxed text-ink">
                {displayText(project.originalClientMessage)}
              </p>
            </section>

            {/* 2. Project Overview */}
            <section className="border-t border-line pt-6">
              <h2 className="font-serif text-xl font-medium text-burgundy">
                2. Project Overview
              </h2>
              <dl className="mt-4 grid gap-4 sm:grid-cols-2">
                <BriefRow
                  label="Project Title"
                  value={overview.projectTitle || project.projectTitle}
                />
                <BriefRow label="Project Type" value={overview.projectType} />
                <div className="sm:col-span-2">
                  <BriefRow
                    label="Project Description"
                    value={overview.projectDescription}
                  />
                </div>
                <div className="sm:col-span-2">
                  <BriefRow
                    label="Summary of Requirements"
                    value={overview.requirementsSummary}
                  />
                </div>
              </dl>
            </section>

            {/* 3. Expected Outcomes */}
            <section className="border-t border-line pt-6">
              <h2 className="font-serif text-xl font-medium text-burgundy">
                3. Expected Outcomes
              </h2>
              <dl className="mt-4 space-y-4">
                <BriefRow
                  label="Client's Expected Results"
                  value={outcomes.expectedResults}
                />
                <div className="grid gap-4 sm:grid-cols-2">
                  <BriefList
                    label="Project Objectives"
                    items={outcomes.projectObjectives}
                  />
                  <BriefList
                    label="Expected Functionality"
                    items={outcomes.expectedFunctionality}
                  />
                </div>
              </dl>
            </section>

            {/* 4. Design Direction */}
            <section className="border-t border-line pt-6">
              <h2 className="font-serif text-xl font-medium text-burgundy">
                4. Design Direction
              </h2>
              <dl className="mt-4 grid gap-4 sm:grid-cols-2">
                <BriefRow
                  label="Confirmed Visual Preferences"
                  value={design.confirmedVisualPreferences}
                />
                <BriefRow
                  label="Colour Preferences"
                  value={design.colourPreferences}
                />
                <BriefRow
                  label="Typography Preferences"
                  value={design.typographyPreferences}
                />
                <BriefRow
                  label="Unconfirmed Design Preferences"
                  value={design.unconfirmedDesignPreferences}
                />
                <div className="sm:col-span-2">
                  <BriefList
                    label="Design References"
                    items={design.designReferences}
                  />
                </div>
              </dl>
            </section>

            {/* 5. Timeline */}
            <section className="border-t border-line pt-6">
              <h2 className="font-serif text-xl font-medium text-burgundy">
                5. Timeline
              </h2>
              <dl className="mt-4 grid gap-4 sm:grid-cols-2">
                <BriefRow
                  label="Project Deadline"
                  value={timeline.projectDeadline}
                />
                <BriefRow
                  label="Expected Duration"
                  value={timeline.expectedDuration}
                />
                <BriefList label="Milestones" items={timeline.milestones} />
                <BriefRow
                  label="Delivery Schedule"
                  value={timeline.deliverySchedule}
                />
              </dl>
            </section>

            {/* 6. Questions for Client */}
            <section className="border-t border-line pt-6">
              <h2 className="font-serif text-xl font-medium text-burgundy">
                6. Questions for Client
              </h2>
              <dl className="mt-4">
                <BriefList
                  label="Open Clarification Questions"
                  items={brief.questionsForClient}
                />
              </dl>
            </section>

            {/* 7. Constraints & Notes */}
            <section className="border-t border-line pt-6">
              <h2 className="font-serif text-xl font-medium text-burgundy">
                7. Constraints &amp; Notes
              </h2>
              <dl className="mt-4 grid gap-4 sm:grid-cols-2">
                <BriefRow
                  label="Missing Resources"
                  value={constraints.missingResources}
                />
                <BriefRow
                  label="Unconfirmed Requirements"
                  value={constraints.unconfirmedRequirements}
                />
                <BriefRow
                  label="Project Limitations"
                  value={constraints.projectLimitations}
                />
                <BriefRow
                  label="Important Dependencies"
                  value={constraints.importantDependencies}
                />
                <div className="sm:col-span-2">
                  <BriefRow
                    label="Items Requiring Client Approval"
                    value={constraints.itemsRequiringApproval}
                  />
                </div>
              </dl>
            </section>

            {/* Footer Metadata: Last Updated & Version Number */}
            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-5 text-xs text-ink-muted">
              <span>Last Updated: {formatDateLabel(project.updatedAt)}</span>
              <span>Version: v{project.versionNumber || 1}.0</span>
            </footer>
          </div>
        )}
      </article>

      {/* Final Workflow Page: Previous only (no Next button) */}
      <WorkflowFooter
        onPrevious={onPrevious}
        previousLabel="Previous · Questions & Checklist"
      />
    </div>
  )
}
