import {
  createProjectRecord,
  createUserModel,
} from '../types/models'

const STORAGE_KEYS = {
  SESSION: 'clarivio_active_session',
  USER_PREFIX: 'clarivio_user_',
  PROJECTS_PREFIX: 'clarivio_projects_',
}

/**
 * Optional runtime adapters for connecting real backend, database,
 * and AI-agent implementations without touching UI components.
 */
const adapters = {
  auth: null,
  users: null,
  projects: null,
  aiAgent: null,
}

export function configureClarivioAdapters(nextAdapters = {}) {
  Object.assign(adapters, nextAdapters)
}

export function isBackendAuthConfigured() {
  return Boolean(adapters.auth)
}

export function isAIAgentConfigured() {
  return Boolean(adapters.aiAgent)
}

function readJson(key, fallback) {
  if (typeof window === 'undefined') return fallback
  try {
    const raw = window.localStorage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

function writeJson(key, value) {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // Ignore storage quota / restricted environment errors
  }
}

function removeKey(key) {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.removeItem(key)
  } catch {
    // Ignore storage errors
  }
}

function deriveTitleFromMessage(message = '') {
  const firstLine = message.trim().split(/[\r\n.!?]/)[0]?.trim() ?? ''
  if (!firstLine) return 'Untitled Project'
  const words = firstLine.split(/\s+/).filter(Boolean).slice(0, 6)
  const joined = words.join(' ')
  return words.length >= 6 ? `${joined}...` : joined
}

function computeCompletionStatus(checklist = []) {
  const total = checklist.length
  const completed = checklist.filter((item) => Boolean(item.completed)).length
  const percentage = total > 0 ? Math.round((completed / total) * 100) : 0
  return { completed, total, percentage }
}

export async function loginWithBackend({ email, password }) {
  if (!email?.trim() || !password) {
    throw new Error('Please enter both your email address and password.')
  }

  if (!adapters.auth?.login) {
    throw new Error(
      'Backend authentication is not connected yet. Configure an auth adapter or continue as Guest.'
    )
  }

  const user = await adapters.auth.login({
    email: email.trim(),
    password,
  })
  const normalized = createUserModel(user)
  writeJson(STORAGE_KEYS.SESSION, normalized)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}${normalized.userId}`, normalized)
  return normalized
}

export async function signUpWithBackend({
  fullName,
  username,
  email,
  password,
}) {
  if (!fullName?.trim() || !username?.trim() || !email?.trim() || !password) {
    throw new Error('Please complete all required registration fields.')
  }

  if (!adapters.auth?.signUp) {
    throw new Error(
      'Backend registration is not connected yet. Configure an auth adapter or continue as Guest.'
    )
  }

  const user = await adapters.auth.signUp({
    fullName: fullName.trim(),
    username: username.trim(),
    email: email.trim(),
    password,
  })
  const normalized = createUserModel(user)
  writeJson(STORAGE_KEYS.SESSION, normalized)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}${normalized.userId}`, normalized)
  return normalized
}

export async function startGuestSession() {
  const existingGuest = readJson(`${STORAGE_KEYS.USER_PREFIX}guest`, null)
  const guestUser = createUserModel({
    userId: 'guest',
    fullName: existingGuest?.fullName || 'Guest',
    username: existingGuest?.username || 'Guest',
    email: existingGuest?.email || '',
    contactNumber: existingGuest?.contactNumber || '',
    profilePicture: existingGuest?.profilePicture || '',
    preferredLanguage: existingGuest?.preferredLanguage || 'English',
    themePreference: existingGuest?.themePreference || 'light',
  })
  writeJson(STORAGE_KEYS.SESSION, guestUser)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}guest`, guestUser)
  return guestUser
}

export function getActiveSession() {
  const session = readJson(STORAGE_KEYS.SESSION, null)
  return session?.userId ? createUserModel(session) : null
}

export async function logoutSession() {
  if (adapters.auth?.logout) {
    await adapters.auth.logout()
  }
  removeKey(STORAGE_KEYS.SESSION)
}

export async function updateUserProfile(userId, updates) {
  if (!userId) {
    throw new Error('No authenticated user session found.')
  }

  const current =
    readJson(`${STORAGE_KEYS.USER_PREFIX}${userId}`, null) ||
    getActiveSession() ||
    createUserModel({ userId })

  const nextUser = createUserModel({
    ...current,
    ...updates,
    userId,
  })

  if (adapters.users?.updateProfile) {
    const remoteUser = await adapters.users.updateProfile(userId, nextUser)
    const normalized = createUserModel(remoteUser)
    writeJson(STORAGE_KEYS.SESSION, normalized)
    writeJson(`${STORAGE_KEYS.USER_PREFIX}${userId}`, normalized)
    return normalized
  }

  writeJson(STORAGE_KEYS.SESSION, nextUser)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}${userId}`, nextUser)
  return nextUser
}

export async function fetchUserProjects(userId) {
  if (!userId) return []

  if (adapters.projects?.list) {
    const remoteProjects = await adapters.projects.list(userId)
    const scoped = Array.isArray(remoteProjects)
      ? remoteProjects.filter((p) => p.userId === userId)
      : []
    writeJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, scoped)
    return scoped
  }

  const stored = readJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, [])
  return Array.isArray(stored)
    ? stored.filter((project) => project.userId === userId)
    : []
}

function persistUserProjects(userId, projects) {
  const scoped = projects.filter((project) => project.userId === userId)
  writeJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, scoped)
  return scoped
}

export async function createProjectRequest({
  userId,
  originalClientMessage,
  attachments = [],
}) {
  const trimmed = originalClientMessage?.trim()
  if (!userId) {
    throw new Error('You must be signed in to submit a request.')
  }
  if (!trimmed) {
    throw new Error('Please enter or paste a client request before submitting.')
  }

  const now = new Date().toISOString()
  let record = createProjectRecord({
    projectId: `proj-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    userId,
    projectTitle: deriveTitleFromMessage(trimmed),
    originalClientMessage: trimmed,
    attachments,
    createdAt: now,
    updatedAt: now,
    status: 'In Progress',
    versionNumber: 1,
  })

  if (adapters.projects?.create) {
    record = await adapters.projects.create(record)
  }

  if (adapters.aiAgent?.analyzeRequest) {
    const aiResult = await adapters.aiAgent.analyzeRequest(record)
    record = {
      ...record,
      ...aiResult,
      updatedAt: new Date().toISOString(),
    }
  }

  const existing = await fetchUserProjects(userId)
  persistUserProjects(userId, [record, ...existing])
  return record
}

export async function runProjectAnalysis(userId, project) {
  if (!adapters.aiAgent?.analyzeRequest) {
    throw new Error(
      'AI Agent integration is not connected yet. Connect adapters.aiAgent to generate analysis.'
    )
  }

  const aiResult = await adapters.aiAgent.analyzeRequest(project)
  const updatedProject = {
    ...project,
    ...aiResult,
    updatedAt: new Date().toISOString(),
  }

  if (adapters.projects?.update) {
    await adapters.projects.update(updatedProject)
  }

  const existing = await fetchUserProjects(userId)
  persistUserProjects(
    userId,
    existing.map((p) =>
      p.projectId === updatedProject.projectId ? updatedProject : p
    )
  )
  return updatedProject
}

export async function toggleProjectChecklistItem(userId, projectId, itemId) {
  const existing = await fetchUserProjects(userId)
  let updatedProject = null

  const nextProjects = existing.map((project) => {
    if (project.projectId !== projectId || project.userId !== userId) {
      return project
    }

    const nextChecklist = project.questionsAndChecklist.deliverablesChecklist.map(
      (item) =>
        item.id === itemId ? { ...item, completed: !item.completed } : item
    )

    updatedProject = {
      ...project,
      updatedAt: new Date().toISOString(),
      questionsAndChecklist: {
        ...project.questionsAndChecklist,
        deliverablesChecklist: nextChecklist,
        completionStatus: computeCompletionStatus(nextChecklist),
      },
    }
    return updatedProject
  })

  if (!updatedProject) {
    throw new Error('Project not found for this user.')
  }

  if (adapters.projects?.update) {
    await adapters.projects.update(updatedProject)
  }

  persistUserProjects(userId, nextProjects)
  return updatedProject
}

export async function saveProjectBriefUpdates(
  userId,
  projectId,
  nextBrief,
  markCompleted = true
) {
  const existing = await fetchUserProjects(userId)
  let updatedProject = null

  const nextProjects = existing.map((project) => {
    if (project.projectId !== projectId || project.userId !== userId) {
      return project
    }

    const nextTitle =
      nextBrief?.projectOverview?.projectTitle?.trim() || project.projectTitle

    updatedProject = {
      ...project,
      projectTitle: nextTitle,
      updatedAt: new Date().toISOString(),
      status: markCompleted ? 'Completed' : project.status,
      versionNumber: (project.versionNumber || 1) + 1,
      projectBrief: nextBrief,
    }
    return updatedProject
  })

  if (!updatedProject) {
    throw new Error('Project not found for this user.')
  }

  if (adapters.projects?.update) {
    await adapters.projects.update(updatedProject)
  }

  persistUserProjects(userId, nextProjects)
  return updatedProject
}
