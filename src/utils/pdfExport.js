import { jsPDF } from 'jspdf'

function valueOrNotSpecified(value) {
  if (Array.isArray(value)) {
    const cleaned = value.map((item) => String(item).trim()).filter(Boolean)
    return cleaned.length > 0 ? cleaned : ['Not specified']
  }
  const str = typeof value === 'string' ? value.trim() : ''
  return str || 'Not specified'
}

export function formatBriefAsPlainText(project) {
  const brief = project.projectBrief || {}
  const overview = brief.projectOverview || {}
  const outcomes = brief.expectedOutcomes || {}
  const design = brief.designDirection || {}
  const timeline = brief.timeline || {}
  const constraints = brief.constraintsAndNotes || {}
  const details = brief.structuredDetails || {}
  const confirmedList =
    details.confirmedRequirements ||
    (project.analysis?.confirmedInformation || []).map((i) => i.title || i.text || String(i))
  const unclearList =
    details.unclearRequirements ||
    (project.analysis?.unclearInformation || []).map((i) => i.title || i.text || String(i))
  const missingList =
    details.missingInformation ||
    (project.analysis?.missingInformation || []).map((i) => i.title || i.text || String(i))
  const evidenceList =
    details.evidence ||
    (project.clarityHub?.evidenceTracking || []).map((ev) => ev?.excerpt || '').filter(Boolean)
  const checklistItems = (project.questionsAndChecklist?.deliverablesChecklist || []).map(
    (d) => `[${d.completed ? 'x' : ' '}] ${d.text}`
  )

  const lines = [
    `CLARIVIO — PROJECT BRIEF`,
    `Title: ${valueOrNotSpecified(overview.projectTitle || project.projectTitle)}`,
    `Version: v${project.versionNumber || 1}.0 | Last Updated: ${formatDateLabel(project.updatedAt)}`,
    '',
    '1. CLIENT’S ORIGINAL MESSAGE',
    valueOrNotSpecified(project.originalClientMessage),
    '',
    '2. PROJECT OVERVIEW',
    `Project Title: ${valueOrNotSpecified(overview.projectTitle || project.projectTitle)}`,
    `Project Type: ${valueOrNotSpecified(overview.projectType)}`,
    `Description: ${valueOrNotSpecified(overview.projectDescription)}`,
    `Requirements Summary: ${valueOrNotSpecified(overview.requirementsSummary)}`,
    '',
    '3. CLIENT REQUIREMENTS & EVIDENCE',
    'Confirmed Requirements:',
    ...valueOrNotSpecified(confirmedList).map((x) => `- ${x}`),
    'Unclear Requirements:',
    ...valueOrNotSpecified(unclearList).map((x) => `- ${x}`),
    'Missing Information:',
    ...valueOrNotSpecified(missingList).map((x) => `- ${x}`),
    'Supporting Client Evidence:',
    ...valueOrNotSpecified(evidenceList).map((x) => `- ${x}`),
    '',
    '4. EXPECTED OUTCOMES',
    `Expected Results: ${valueOrNotSpecified(outcomes.expectedResults)}`,
    'Project Objectives:',
    ...valueOrNotSpecified(outcomes.projectObjectives).map((x) => `- ${x}`),
    'Expected Functionality:',
    ...valueOrNotSpecified(outcomes.expectedFunctionality).map((x) => `- ${x}`),
    '',
    '5. DESIGN DIRECTION',
    `Confirmed Visual Preferences: ${valueOrNotSpecified(design.confirmedVisualPreferences)}`,
    `Colour Preferences: ${valueOrNotSpecified(design.colourPreferences)}`,
    `Typography Preferences: ${valueOrNotSpecified(design.typographyPreferences)}`,
    'Design References:',
    ...valueOrNotSpecified(design.designReferences).map((x) => `- ${x}`),
    `Unconfirmed Design Preferences: ${valueOrNotSpecified(design.unconfirmedDesignPreferences)}`,
    '',
    '6. BUDGET & TIMELINE',
    `Budget: ${valueOrNotSpecified(details.budget || timeline.expectedDuration?.replace(/^Budget:\s*/i, ''))}`,
    `Project Deadline: ${valueOrNotSpecified(timeline.projectDeadline)}`,
    'Milestones:',
    ...valueOrNotSpecified(timeline.milestones).map((x) => `- ${x}`),
    `Delivery Schedule: ${valueOrNotSpecified(timeline.deliverySchedule)}`,
    '',
    '7. QUESTIONS FOR CLIENT',
    ...valueOrNotSpecified(brief.questionsForClient).map(
      (q, i) => `${i + 1}. ${q}`
    ),
    '',
    '8. DELIVERABLES & CHECKLIST',
    ...valueOrNotSpecified(checklistItems).map((x) => `- ${x}`),
    '',
    '9. CONSTRAINTS & NOTES',
    `Missing Resources: ${valueOrNotSpecified(constraints.missingResources)}`,
    `Unconfirmed Requirements: ${valueOrNotSpecified(constraints.unconfirmedRequirements)}`,
    `Project Limitations: ${valueOrNotSpecified(constraints.projectLimitations)}`,
    `Important Dependencies: ${valueOrNotSpecified(constraints.importantDependencies)}`,
    `Items Requiring Client Approval: ${valueOrNotSpecified(constraints.itemsRequiringApproval)}`,
  ]

  return lines.join('\n')
}

export function formatDateLabel(isoString) {
  if (!isoString) return 'Not Specified'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return String(isoString)
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function downloadProjectBriefPdf(project) {
  const doc = new jsPDF({
    orientation: 'portrait',
    unit: 'pt',
    format: 'a4',
  })

  const pageWidth = doc.internal.pageSize.getWidth()
  const pageHeight = doc.internal.pageSize.getHeight()
  const marginX = 48
  const maxLineWidth = pageWidth - marginX * 2
  let cursorY = 56

  const ensureSpace = (neededHeight = 28) => {
    if (cursorY + neededHeight > pageHeight - 54) {
      doc.addPage()
      cursorY = 54
    }
  }

  const addSectionHeading = (title) => {
    ensureSpace(34)
    doc.setDrawColor(223, 212, 196)
    doc.line(marginX, cursorY, pageWidth - marginX, cursorY)
    cursorY += 18
    doc.setFont('times', 'bold')
    doc.setFontSize(13)
    doc.setTextColor(109, 31, 53)
    doc.text(title, marginX, cursorY)
    cursorY += 16
  }

  const addField = (label, rawValue) => {
    const values = Array.isArray(rawValue)
      ? valueOrNotSpecified(rawValue)
      : [valueOrNotSpecified(rawValue)]

    if (label) {
      ensureSpace(22)
      doc.setFont('helvetica', 'bold')
      doc.setFontSize(9.5)
      doc.setTextColor(83, 74, 70)
      doc.text(label.toUpperCase(), marginX, cursorY)
      cursorY += 13
    }

    doc.setFont('helvetica', 'normal')
    doc.setFontSize(10.5)
    doc.setTextColor(26, 22, 21)

    for (const entry of values) {
      const displayLine = Array.isArray(rawValue) ? `• ${entry}` : entry
      const wrapped = doc.splitTextToSize(displayLine, maxLineWidth)
      for (const line of wrapped) {
        ensureSpace(16)
        doc.text(line, marginX, cursorY)
        cursorY += 14
      }
    }
    cursorY += 6
  }

  // Document Header
  doc.setFont('times', 'bold')
  doc.setFontSize(22)
  doc.setTextColor(109, 31, 53)
  doc.text('Clarivio', marginX, cursorY)

  doc.setFont('helvetica', 'normal')
  doc.setFontSize(10)
  doc.setTextColor(83, 74, 70)
  const metaText = `Version v${project.versionNumber || 1}.0   |   Last Updated: ${formatDateLabel(project.updatedAt)}`
  doc.text(metaText, pageWidth - marginX, cursorY, { align: 'right' })
  cursorY += 22

  const brief = project.projectBrief || {}
  const overview = brief.projectOverview || {}
  const outcomes = brief.expectedOutcomes || {}
  const design = brief.designDirection || {}
  const timeline = brief.timeline || {}
  const constraints = brief.constraintsAndNotes || {}
  const details = brief.structuredDetails || {}
  const confirmedList =
    details.confirmedRequirements ||
    (project.analysis?.confirmedInformation || []).map((i) => i.title || i.text || String(i))
  const unclearList =
    details.unclearRequirements ||
    (project.analysis?.unclearInformation || []).map((i) => i.title || i.text || String(i))
  const missingList =
    details.missingInformation ||
    (project.analysis?.missingInformation || []).map((i) => i.title || i.text || String(i))
  const evidenceList =
    details.evidence ||
    (project.clarityHub?.evidenceTracking || []).map((ev) => ev?.excerpt || '').filter(Boolean)
  const checklistItems = (project.questionsAndChecklist?.deliverablesChecklist || []).map(
    (d) => `[${d.completed ? 'x' : ' '}] ${d.text}`
  )

  doc.setFont('times', 'bold')
  doc.setFontSize(16)
  doc.setTextColor(26, 22, 21)
  const docTitleLines = doc.splitTextToSize(
    valueOrNotSpecified(overview.projectTitle || project.projectTitle),
    maxLineWidth
  )
  for (const line of docTitleLines) {
    doc.text(line, marginX, cursorY)
    cursorY += 18
  }
  cursorY += 6

  addSectionHeading("1. Client's Original Message")
  addField('', project.originalClientMessage)

  addSectionHeading('2. Project Overview')
  addField('Project Title', overview.projectTitle || project.projectTitle)
  addField('Project Type', overview.projectType)
  addField('Project Description', overview.projectDescription)
  addField('Summary of Requirements', overview.requirementsSummary)

  addSectionHeading('3. Client Requirements & Evidence')
  addField('Confirmed Requirements', confirmedList)
  addField('Unclear Requirements', unclearList)
  addField('Missing Information', missingList)
  addField('Supporting Client Evidence', evidenceList)

  addSectionHeading('4. Expected Outcomes')
  addField('Expected Results', outcomes.expectedResults)
  addField('Project Objectives', outcomes.projectObjectives)
  addField('Expected Functionality', outcomes.expectedFunctionality)

  addSectionHeading('5. Design Direction')
  addField('Confirmed Visual Preferences', design.confirmedVisualPreferences)
  addField('Colour Preferences', design.colourPreferences)
  addField('Typography Preferences', design.typographyPreferences)
  addField('Design References', design.designReferences)
  addField('Unconfirmed Design Preferences', design.unconfirmedDesignPreferences)

  addSectionHeading('6. Budget & Timeline')
  addField('Budget', details.budget || timeline.expectedDuration?.replace(/^Budget:\s*/i, ''))
  addField('Project Deadline', timeline.projectDeadline)
  addField('Milestones', timeline.milestones)
  addField('Delivery Schedule', timeline.deliverySchedule)

  addSectionHeading('7. Questions for Client')
  addField('', brief.questionsForClient)

  addSectionHeading('8. Deliverables & Checklist')
  addField('', checklistItems)

  addSectionHeading('9. Constraints & Notes')
  addField('Missing Resources', constraints.missingResources)
  addField('Unconfirmed Requirements', constraints.unconfirmedRequirements)
  addField('Project Limitations', constraints.projectLimitations)
  addField('Important Dependencies', constraints.importantDependencies)
  addField('Items Requiring Client Approval', constraints.itemsRequiringApproval)

  const safeFileName = (overview.projectTitle || project.projectTitle || 'clarivio-project-brief')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')

  doc.save(`${safeFileName || 'clarivio-project-brief'}-v${project.versionNumber || 1}.pdf`)
}
