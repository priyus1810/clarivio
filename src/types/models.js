/**
 * Frontend data model factories compatible with future backend, database,
 * and AI-agent integration.
 */

export function createUserModel(overrides = {}) {
  return {
    userId: '',
    fullName: '',
    username: '',
    email: '',
    contactNumber: '',
    profilePicture: '',
    preferredLanguage: 'English',
    themePreference: 'light',
    ...overrides,
  }
}

export function createEmptyProjectAnalysis() {
  return {
    aiAnalysis: null,
    confirmedInformation: [],
    unclearInformation: [],
    missingInformation: [],
  }
}

export function createEmptyClarityHub() {
  return {
    projectClarity: null,
    evidenceTracking: [],
    vagueWordDetection: [],
    otherAnalysisResults: [],
  }
}

export function createEmptyVisualResources() {
  return {
    visualSuggestions: [],
    moodboards: [],
    referenceImages: [],
    designRecommendations: [],
  }
}

export function createEmptyQuestionsAndChecklist() {
  return {
    clarificationQuestions: [],
    deliverablesChecklist: [],
    completionStatus: {
      completed: 0,
      total: 0,
      percentage: 0,
    },
  }
}

export function createEmptyProjectBrief() {
  return {
    projectOverview: {
      projectTitle: '',
      projectType: '',
      projectDescription: '',
      requirementsSummary: '',
    },
    expectedOutcomes: {
      expectedResults: '',
      projectObjectives: [],
      expectedFunctionality: [],
    },
    designDirection: {
      confirmedVisualPreferences: '',
      colourPreferences: '',
      typographyPreferences: '',
      designReferences: [],
      unconfirmedDesignPreferences: '',
    },
    timeline: {
      projectDeadline: '',
      expectedDuration: '',
      milestones: [],
      deliverySchedule: '',
    },
    questionsForClient: [],
    constraintsAndNotes: {
      missingResources: '',
      unconfirmedRequirements: '',
      projectLimitations: '',
      importantDependencies: '',
      itemsRequiringApproval: '',
    },
  }
}

export function createProjectRecord({
  projectId,
  userId,
  projectTitle = '',
  originalClientMessage = '',
  attachments = [],
  createdAt = new Date().toISOString(),
  updatedAt = new Date().toISOString(),
  status = 'In Progress',
  versionNumber = 1,
}) {
  return {
    projectId,
    userId,
    projectTitle,
    originalClientMessage,
    attachments,
    createdAt,
    updatedAt,
    status,
    versionNumber,
    analysis: createEmptyProjectAnalysis(),
    clarityHub: createEmptyClarityHub(),
    visualResources: createEmptyVisualResources(),
    questionsAndChecklist: createEmptyQuestionsAndChecklist(),
    projectBrief: createEmptyProjectBrief(),
  }
}
