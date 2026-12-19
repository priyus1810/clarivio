import { useEffect, useState } from 'react'
import { ArrowLeftIcon, PlusIcon, TrashIcon } from '../components/icons/Icons'
import { downloadProjectBriefPdf, formatDateLabel } from '../utils/pdfExport'

function displayValue(value) {
  const str = typeof value === 'string' ? value.trim() : ''
  return str || 'Not Specified'
}

function renderEntryText(item) {
  if (typeof item === 'string') return item
  if (item && typeof item === 'object') {
    if (item.requirementTitle) {
      return item.excerpt
        ? `${item.requirementTitle} (${item.classificationLabel || item.classification || 'Evidence'}): ${item.excerpt}`
        : `${item.requirementTitle} (${item.classificationLabel || 'Missing'}) — ${item.noEvidenceReason || 'Not mentioned in client message.'}`
    }
    return (
      item.text ||
      item.excerpt ||
      item.detail ||
      item.description ||
      item.title ||
      item.term ||
      ''
    )
  }
  return ''
}

function CompleteProjectRecord({
  project,
  onBack,
  onOpenInWorkspace,
  onFetchProjectHistory,
  onFetchReportVersion,
}) {
  const [versionSummaries, setVersionSummaries] = useState([])
  const [versionOverride, setVersionOverride] = useState(null)
  const [isLoadingVersion, setIsLoadingVersion] = useState(false)

  useEffect(() => {
    let ignore = false
    async function loadVersions() {
      if (!onFetchProjectHistory || !project?.projectId) return
      try {
        const history = await onFetchProjectHistory(project.projectId)
        if (!ignore && Array.isArray(history?.reports)) {
          setVersionSummaries(history.reports)
        }
      } catch {
        // Ignore if project exists only in local cache
      }
    }
    loadVersions()
    return () => {
      ignore = true
    }
  }, [project?.projectId, project?.versionNumber, onFetchProjectHistory])

  const selectedVersionNumber =
    versionOverride?.versionNumber ?? (project.versionNumber || 1)
  const activeRecord = versionOverride?.record || project

  const handleSelectVersion = async (versionNum) => {
    if (!onFetchReportVersion || versionNum === selectedVersionNumber) return
    if (versionNum === (project.versionNumber || 1)) {
      setVersionOverride(null)
      return
    }
    setIsLoadingVersion(true)
    try {
      const versionRecord = await onFetchReportVersion(
        project.projectId,
        versionNum,
        project
      )
      if (versionRecord) {
        setVersionOverride({ versionNumber: versionNum, record: versionRecord })
      }
    } finally {
      setIsLoadingVersion(false)
    }
  }

  const analysis = activeRecord.analysis || {}
  const clarityHub = activeRecord.clarityHub || {}
  const visualResources = activeRecord.visualResources || {}
  const qc = activeRecord.questionsAndChecklist || {}
  const brief = activeRecord.projectBrief || {}

  const overview = brief.projectOverview || {}
  const outcomes = brief.expectedOutcomes || {}
  const design = brief.designDirection || {}
  const timeline = brief.timeline || {}
  const constraints = brief.constraintsAndNotes || {}

  const checklist = qc.deliverablesChecklist || []
  const completedCount = checklist.filter((item) => item.completed).length
  const visualMedia = [
    ...(visualResources.moodboards || []),
    ...(visualResources.referenceImages || []),
  ]

  return (
    <div className="flex flex-1 flex-col">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <button
            type="button"
            onClick={onBack}
            className="mb-3 inline-flex items-center gap-1.5 text-xs font-medium text-ink-muted transition-colors hover:text-burgundy"
          >
            <ArrowLeftIcon className="h-3.5 w-3.5" />
            <span>Back to History</span>
          </button>
          <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
            {activeRecord.projectTitle || 'Project Record'}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-ink-muted">
            <span>Status: {activeRecord.status || 'In Progress'}</span>
            <span>·</span>
            <span>Version: v{activeRecord.versionNumber || 1}.0</span>
            <span>·</span>
            <span>Created: {formatDateLabel(activeRecord.createdAt)}</span>
            <span>·</span>
            <span>Last Updated: {formatDateLabel(activeRecord.updatedAt)}</span>
          </div>

          {versionSummaries.length > 1 && (
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-ink-muted">
                Archived Versions:
              </span>
              {versionSummaries.map((ver) => {
                const isSelected = ver.report_version === selectedVersionNumber
                return (
                  <button
                    key={ver.report_version}
                    type="button"
                    disabled={isLoadingVersion}
                    onClick={() => handleSelectVersion(ver.report_version)}
                    className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                      isSelected
                        ? 'bg-burgundy text-burgundy-contrast'
                        : 'border border-line-strong bg-offwhite text-ink hover:bg-champagne'
                    }`}
                  >
                    v{ver.report_version}.0 ({ver.clarity_score}%)
                  </button>
                )
              })}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {onOpenInWorkspace && (
            <button
              type="button"
              onClick={() => onOpenInWorkspace(project.projectId)}
              className="rounded-full border border-burgundy-border bg-burgundy-soft px-5 py-2.5 text-sm font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast"
            >
              Open in Workspace
            </button>
          )}
          <button
            type="button"
            onClick={() => downloadProjectBriefPdf(activeRecord)}
            className="rounded-full bg-burgundy px-5 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
          >
            Download PDF
          </button>
        </div>
      </div>

      {/* ONE continuous, scrollable snapshot across all 5 workflow stages */}
      <div className="space-y-6">
        {/* A. New Request Information */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            A. New Request Information
          </h2>

          <div className="mt-5 space-y-5">
            <div>
              <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                Complete Original Client Message
              </h3>
              <p className="mt-2 whitespace-pre-wrap rounded-xl border border-line bg-cream-elevated px-4 py-3.5 text-sm leading-relaxed text-ink">
                {displayValue(activeRecord.originalClientMessage)}
              </p>
            </div>

            <div>
              <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                Requirement Summary
              </h3>
              {analysis.aiAnalysis ? (
                <div className="mt-2 rounded-xl border border-line bg-cream-elevated px-4 py-3.5 text-sm leading-relaxed text-ink">
                  {typeof analysis.aiAnalysis === 'string'
                    ? analysis.aiAnalysis
                    : analysis.aiAnalysis.summary ||
                      JSON.stringify(analysis.aiAnalysis)}
                </div>
              ) : (
                <p className="mt-2 text-sm text-ink-muted">
                  No requirement summary recorded for this project.
                </p>
              )}
            </div>

            <div className="grid gap-4 lg:grid-cols-3">
              <div className="rounded-xl border border-line bg-cream-elevated p-4">
                <h3 className="text-xs font-semibold tracking-wider text-ink uppercase">
                  Confirmed Information
                </h3>
                {(analysis.confirmedInformation || []).length > 0 ? (
                  <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-ink">
                    {analysis.confirmedInformation.map((item, i) => (
                      <li key={i} className="rounded-lg border border-line bg-offwhite p-2.5">
                        {renderEntryText(item)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2.5 text-xs text-ink-muted">None recorded.</p>
                )}
              </div>

              <div className="rounded-xl border border-burgundy-border bg-burgundy-soft/30 p-4">
                <h3 className="text-xs font-semibold tracking-wider text-burgundy uppercase">
                  Unclear Information
                </h3>
                {(analysis.unclearInformation || []).length > 0 ? (
                  <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-ink">
                    {analysis.unclearInformation.map((item, i) => (
                      <li key={i} className="rounded-lg border border-burgundy-border/60 bg-offwhite p-2.5">
                        {renderEntryText(item)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2.5 text-xs text-ink-muted">None recorded.</p>
                )}
              </div>

              <div className="rounded-xl border border-line-strong bg-champagne/40 p-4">
                <h3 className="text-xs font-semibold tracking-wider text-ink uppercase">
                  Missing Information
                </h3>
                {(analysis.missingInformation || []).length > 0 ? (
                  <ul className="mt-2.5 space-y-2 text-xs leading-relaxed text-ink-muted">
                    {analysis.missingInformation.map((item, i) => (
                      <li key={i} className="rounded-lg border border-line bg-offwhite p-2.5">
                        {renderEntryText(item)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2.5 text-xs text-ink-muted">None recorded.</p>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* B. Clarity Hub Information */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            B. Clarity Hub Information
          </h2>

          <div className="mt-5 space-y-5">
            <div>
              <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                Project Clarity Results
              </h3>
              {clarityHub.projectClarity ? (
                <div className="mt-2 rounded-xl border border-line bg-cream-elevated p-4">
                  {typeof clarityHub.projectClarity.score === 'number' && (
                    <p className="font-display text-2xl font-semibold text-burgundy">
                      {clarityHub.projectClarity.score}%
                    </p>
                  )}
                  {clarityHub.projectClarity.summary && (
                    <p className="mt-1 text-sm text-ink">
                      {clarityHub.projectClarity.summary}
                    </p>
                  )}
                  {Array.isArray(clarityHub.projectClarity.dimensions) && (
                    <div className="mt-3 grid gap-2 sm:grid-cols-3">
                      {clarityHub.projectClarity.dimensions.map((d) => (
                        <div
                          key={d.label}
                          className="rounded-lg border border-line bg-offwhite px-3 py-2 text-xs"
                        >
                          <span className="font-medium text-ink">{d.label}:</span>{' '}
                          <span className="text-burgundy">{d.score}%</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                <p className="mt-2 text-sm text-ink-muted">
                  No project clarity results recorded.
                </p>
              )}
            </div>

            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                  Evidence Tracking
                </h3>
                {(clarityHub.evidenceTracking || []).length > 0 ? (
                  <ul className="mt-2 space-y-2 text-xs leading-relaxed text-ink">
                    {clarityHub.evidenceTracking.map((item, i) => (
                      <li key={i} className="rounded-xl border border-line bg-cream-elevated p-3">
                        {renderEntryText(item)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-ink-muted">
                    No evidence tracking recorded.
                  </p>
                )}
              </div>

              <div>
                <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                  Vague Word Detection
                </h3>
                {(clarityHub.vagueWordDetection || []).length > 0 ? (
                  <ul className="mt-2 space-y-2 text-xs leading-relaxed text-ink">
                    {clarityHub.vagueWordDetection.map((item, i) => (
                      <li key={i} className="rounded-xl border border-burgundy-border bg-burgundy-soft/30 p-3">
                        {typeof item === 'string'
                          ? item
                          : `${item.term ? `"${item.term}" — ` : ''}${item.reason || item.suggestion || ''}`}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-ink-muted">
                    No vague words recorded.
                  </p>
                )}
              </div>
            </div>

            {(clarityHub.otherAnalysisResults || []).length > 0 && (
              <div>
                <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                  Additional Clarity Analysis
                </h3>
                <ul className="mt-2 space-y-2 text-sm text-ink">
                  {clarityHub.otherAnalysisResults.map((item, i) => (
                    <li key={i} className="rounded-xl border border-line bg-cream-elevated p-3">
                      {renderEntryText(item)}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </section>

        {/* C. Visual Resource Information */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            C. Visual Resource Information
          </h2>

          <div className="mt-5 space-y-5">
            {visualMedia.length > 0 ? (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {visualMedia.map((item, idx) => (
                  <div
                    key={item.id || idx}
                    className="overflow-hidden rounded-xl border border-line bg-cream-elevated"
                  >
                    {item.imageUrl && (
                      <img
                        src={item.imageUrl}
                        alt={item.title || 'Saved visual resource'}
                        className="aspect-[4/3] w-full border-b border-line object-cover"
                      />
                    )}
                    <div className="p-3.5">
                      {item.title && (
                        <p className="font-serif text-base font-medium text-ink">
                          {item.title}
                        </p>
                      )}
                      {(item.prompt || item.description) && (
                        <p className="mt-1 text-xs leading-relaxed text-ink-muted">
                          {item.prompt || item.description}
                        </p>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-ink-muted">
                No moodboards or reference images recorded.
              </p>
            )}

            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                  Visual Direction
                </h3>
                {(visualResources.visualSuggestions || []).length > 0 ? (
                  <ul className="mt-2 space-y-2 text-xs leading-relaxed text-ink">
                    {visualResources.visualSuggestions.map((item, i) => (
                      <li key={i} className="rounded-xl border border-line bg-cream-elevated p-3">
                        {renderEntryText(item)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-ink-muted">
                    No visual direction recorded.
                  </p>
                )}
              </div>

              <div>
                <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                  Design Recommendations
                </h3>
                {(visualResources.designRecommendations || []).length > 0 ? (
                  <ul className="mt-2 space-y-2 text-xs leading-relaxed text-ink">
                    {visualResources.designRecommendations.map((item, i) => (
                      <li key={i} className="rounded-xl border border-line bg-cream-elevated p-3">
                        {renderEntryText(item)}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-2 text-sm text-ink-muted">
                    No design recommendations recorded.
                  </p>
                )}
              </div>
            </div>
          </div>
        </section>

        {/* D. Questions & Checklist Information */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            D. Questions &amp; Checklist Information
          </h2>

          <div className="mt-5 grid gap-6 md:grid-cols-2">
            <div>
              <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                Clarification Questions
              </h3>
              {(qc.clarificationQuestions || []).length > 0 ? (
                <ol className="mt-2.5 space-y-2 text-sm text-ink">
                  {qc.clarificationQuestions.map((q, idx) => (
                    <li
                      key={idx}
                      className="rounded-xl border border-line bg-cream-elevated px-3.5 py-2.5"
                    >
                      <span className="font-medium text-burgundy">
                        {idx + 1}.
                      </span>{' '}
                      {typeof q === 'string' ? q : q.text}
                    </li>
                  ))}
                </ol>
              ) : (
                <p className="mt-2 text-sm text-ink-muted">
                  No clarification questions recorded.
                </p>
              )}
            </div>

            <div>
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-medium tracking-wider text-burgundy uppercase">
                  Deliverables Checklist
                </h3>
                <span className="text-xs text-ink-muted">
                  {completedCount} of {checklist.length} completed
                </span>
              </div>

              {checklist.length > 0 ? (
                <ul className="mt-2.5 space-y-2 text-sm">
                  {checklist.map((item) => (
                    <li
                      key={item.id}
                      className="flex items-start gap-2.5 rounded-xl border border-line bg-cream-elevated px-3.5 py-2.5"
                    >
                      <span className="font-medium text-burgundy">
                        {item.completed ? '✓' : '○'}
                      </span>
                      <span
                        className={
                          item.completed
                            ? 'text-ink-subtle line-through'
                            : 'text-ink'
                        }
                      >
                        {item.text}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm text-ink-muted">
                  No deliverables checklist recorded.
                </p>
              )}
            </div>
          </div>
        </section>

        {/* E. Complete Final Project Brief Information */}
        <section className="rounded-2xl border border-line-strong/80 bg-offwhite p-6 shadow-[0_8px_24px_rgba(26,22,21,0.04)] sm:p-7">
          <h2 className="border-b border-line pb-3 font-serif text-2xl font-medium text-ink">
            E. Final Project Brief
          </h2>

          <div className="mt-5 space-y-5 text-sm">
            <div>
              <h3 className="font-serif text-lg font-medium text-burgundy">
                1. Client&apos;s Original Message
              </h3>
              <p className="mt-1.5 whitespace-pre-wrap text-ink">
                {displayValue(activeRecord.originalClientMessage)}
              </p>
            </div>

            <div className="border-t border-line pt-4">
              <h3 className="font-serif text-lg font-medium text-burgundy">
                2. Project Overview
              </h3>
              <p className="mt-1.5 text-ink">
                <strong>Title:</strong>{' '}
                {displayValue(overview.projectTitle || activeRecord.projectTitle)} ·{' '}
                <strong>Type:</strong> {displayValue(overview.projectType)}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>Description:</strong>{' '}
                {displayValue(overview.projectDescription)}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>Requirements:</strong>{' '}
                {displayValue(overview.requirementsSummary)}
              </p>
            </div>

            <div className="border-t border-line pt-4">
              <h3 className="font-serif text-lg font-medium text-burgundy">
                3. Expected Outcomes
              </h3>
              <p className="mt-1.5 text-ink">
                <strong>Expected Results:</strong>{' '}
                {displayValue(outcomes.expectedResults)}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>Objectives:</strong>{' '}
                {(outcomes.projectObjectives || []).length > 0
                  ? outcomes.projectObjectives.join('; ')
                  : 'Not Specified'}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>Functionality:</strong>{' '}
                {(outcomes.expectedFunctionality || []).length > 0
                  ? outcomes.expectedFunctionality.join('; ')
                  : 'Not Specified'}
              </p>
            </div>

            <div className="border-t border-line pt-4">
              <h3 className="font-serif text-lg font-medium text-burgundy">
                4. Design Direction
              </h3>
              <p className="mt-1.5 text-ink">
                <strong>Confirmed Preferences:</strong>{' '}
                {displayValue(design.confirmedVisualPreferences)} ·{' '}
                <strong>Colours:</strong> {displayValue(design.colourPreferences)}{' '}
                · <strong>Typography:</strong>{' '}
                {displayValue(design.typographyPreferences)}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>References:</strong>{' '}
                {(design.designReferences || []).length > 0
                  ? design.designReferences.join(', ')
                  : 'Not Specified'}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>Unconfirmed Preferences:</strong>{' '}
                {displayValue(design.unconfirmedDesignPreferences)}
              </p>
            </div>

            <div className="border-t border-line pt-4">
              <h3 className="font-serif text-lg font-medium text-burgundy">
                5. Timeline
              </h3>
              <p className="mt-1.5 text-ink">
                <strong>Deadline:</strong>{' '}
                {displayValue(timeline.projectDeadline)} ·{' '}
                <strong>Duration:</strong>{' '}
                {displayValue(timeline.expectedDuration)} ·{' '}
                <strong>Delivery Schedule:</strong>{' '}
                {displayValue(timeline.deliverySchedule)}
              </p>
              <p className="mt-1 text-ink-muted">
                <strong>Milestones:</strong>{' '}
                {(timeline.milestones || []).length > 0
                  ? timeline.milestones.join('; ')
                  : 'Not Specified'}
              </p>
            </div>

            <div className="border-t border-line pt-4">
              <h3 className="font-serif text-lg font-medium text-burgundy">
                6. Questions for Client
              </h3>
              <p className="mt-1.5 text-ink-muted">
                {(brief.questionsForClient || []).length > 0
                  ? brief.questionsForClient.join(' | ')
                  : 'Not Specified'}
              </p>
            </div>

            <div className="border-t border-line pt-4">
              <h3 className="font-serif text-lg font-medium text-burgundy">
                7. Constraints &amp; Notes
              </h3>
              <p className="mt-1.5 text-ink-muted">
                <strong>Missing Resources:</strong>{' '}
                {displayValue(constraints.missingResources)} ·{' '}
                <strong>Unconfirmed:</strong>{' '}
                {displayValue(constraints.unconfirmedRequirements)} ·{' '}
                <strong>Limitations:</strong>{' '}
                {displayValue(constraints.projectLimitations)} ·{' '}
                <strong>Dependencies:</strong>{' '}
                {displayValue(constraints.importantDependencies)} ·{' '}
                <strong>Approvals:</strong>{' '}
                {displayValue(constraints.itemsRequiringApproval)}
              </p>
            </div>
          </div>
        </section>
      </div>
    </div>
  )
}

export function HistoryPage({
  projects,
  isLoading = false,
  onAddNewRequest,
  onOpenInWorkspace,
  onDeleteProject,
  pendingDeletes = [],
  onUndoDelete,
  onFetchProjectHistory,
  onFetchReportVersion,
}) {
  const [selectedProjectId, setSelectedProjectId] = useState(null)

  const selectedProject = selectedProjectId
    ? projects.find((p) => p.projectId === selectedProjectId) ?? null
    : null

  if (selectedProject) {
    return (
      <CompleteProjectRecord
        key={`${selectedProject.projectId}-${selectedProject.versionNumber || 1}`}
        project={selectedProject}
        onBack={() => setSelectedProjectId(null)}
        onOpenInWorkspace={onOpenInWorkspace}
        onFetchProjectHistory={onFetchProjectHistory}
        onFetchReportVersion={onFetchReportVersion}
      />
    )
  }

  return (
    <div className="flex flex-1 flex-col">
      <header className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <h1 className="font-display text-3xl font-semibold tracking-[-0.02em] text-ink sm:text-4xl">
          History
        </h1>

        <button
          type="button"
          onClick={onAddNewRequest}
          className="inline-flex items-center gap-2 rounded-full bg-burgundy px-5 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
        >
          <PlusIcon className="h-4 w-4" />
          <span>Add New Request</span>
        </button>
      </header>

      {pendingDeletes.length > 0 && (
        <div className="mb-4 space-y-2">
          {pendingDeletes.map((entry) => (
            <div
              key={entry.projectId}
              role="status"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-burgundy-border bg-offwhite px-4 py-3 text-sm text-ink shadow-[0_6px_18px_rgba(26,22,21,0.06)]"
            >
              <span>
                Deleted{' '}
                <strong className="font-medium">
                  {entry.projectTitle || 'project'}
                </strong>
                . Permanent removal in {entry.secondsRemaining}s.
              </span>
              {onUndoDelete && (
                <button
                  type="button"
                  onClick={() => onUndoDelete(entry.projectId)}
                  className="rounded-full bg-burgundy px-4 py-1.5 text-xs font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
                >
                  Undo Delete ({entry.secondsRemaining}s)
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      <section className="flex-1 rounded-2xl border border-line-strong/80 bg-offwhite shadow-[0_10px_28px_rgba(26,22,21,0.05)]">
        {isLoading ? (
          <div className="p-10 text-center text-sm text-ink-muted">
            Loading project history...
          </div>
        ) : projects.length === 0 ? (
          <div className="flex flex-col items-center justify-center px-6 py-16 text-center">
            <p className="font-serif text-xl font-medium text-ink">
              No saved history
            </p>
            <p className="mt-2 max-w-md text-sm text-ink-muted">
              Projects you submit and save from Dashboard will appear here
              independently.
            </p>
            <button
              type="button"
              onClick={onAddNewRequest}
              className="mt-6 inline-flex items-center gap-2 rounded-full bg-burgundy px-5 py-2.5 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
            >
              <PlusIcon className="h-4 w-4" />
              <span>Add New Request</span>
            </button>
          </div>
        ) : (
          <div className="divide-y divide-line">
            {projects.map((project) => (
              <div
                key={project.projectId}
                className="flex flex-col gap-4 px-6 py-5 transition-colors hover:bg-champagne/25 sm:flex-row sm:items-center sm:justify-between sm:px-7"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <span className="rounded-full border border-burgundy-border bg-burgundy-soft px-2.5 py-0.5 text-xs font-medium text-burgundy">
                      {project.status || 'In Progress'}
                    </span>
                    <span className="text-xs text-ink-subtle">
                      v{project.versionNumber || 1}.0
                    </span>
                  </div>

                  <h2 className="mt-2 font-serif text-xl font-medium text-ink">
                    {project.projectTitle || 'Untitled Project'}
                  </h2>

                  <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted">
                    <span>Created: {formatDateLabel(project.createdAt)}</span>
                    <span>
                      Last Updated: {formatDateLabel(project.updatedAt)}
                    </span>
                  </div>
                </div>

                <div className="flex shrink-0 flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setSelectedProjectId(project.projectId)}
                    className="rounded-full border border-burgundy-border bg-burgundy-soft px-5 py-2 text-xs font-medium text-burgundy transition-colors hover:bg-burgundy hover:text-burgundy-contrast sm:text-sm"
                  >
                    View Brief
                  </button>
                  {onOpenInWorkspace && (
                    <button
                      type="button"
                      onClick={() => onOpenInWorkspace(project.projectId)}
                      className="rounded-full border border-line-strong bg-offwhite px-4 py-2 text-xs font-medium text-ink transition-colors hover:border-burgundy-border hover:bg-champagne sm:text-sm"
                    >
                      Open in Workspace
                    </button>
                  )}
                  {onDeleteProject && (
                    <button
                      type="button"
                      onClick={() => onDeleteProject(project)}
                      aria-label={`Delete ${project.projectTitle || 'project'}`}
                      title="Delete project"
                      className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-line-strong bg-offwhite text-ink-muted transition-colors hover:border-burgundy-border hover:bg-burgundy-soft hover:text-burgundy focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy"
                    >
                      <TrashIcon className="h-4 w-4" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
