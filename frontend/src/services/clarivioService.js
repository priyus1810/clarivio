import {
  createProjectRecord,
  createUserModel,
} from '../types/models.js'

const STORAGE_KEYS = {
  SESSION: 'clarivio_active_session',
  USER_PREFIX: 'clarivio_user_',
  PROJECTS_PREFIX: 'clarivio_projects_',
  DELETED_PROJECTS_PREFIX: 'clarivio_deleted_projects_',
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

function getSessionStorage() {
  if (typeof window === 'undefined') return null
  return window.sessionStorage || window.localStorage || null
}

function isGuestUserId(userId = '') {
  return userId === 'guest' || String(userId).startsWith('guest_')
}

function readJson(key, fallback, useSession = false) {
  if (typeof window === 'undefined') return fallback
  try {
    const storage = useSession ? getSessionStorage() : window.localStorage
    if (!storage) return fallback
    const raw = storage.getItem(key)
    return raw ? JSON.parse(raw) : fallback
  } catch {
    return fallback
  }
}

function writeJson(key, value, useSession = false) {
  if (typeof window === 'undefined') return
  try {
    const storage = useSession ? getSessionStorage() : window.localStorage
    if (!storage) return
    storage.setItem(key, JSON.stringify(value))
  } catch {
    // Ignore storage quota / restricted environment errors
  }
}

function removeKey(key, useSession = false) {
  if (typeof window === 'undefined') return
  try {
    const storage = useSession ? getSessionStorage() : window.localStorage
    storage?.removeItem(key)
  } catch {
    // Ignore storage errors
  }
}

function deriveTitleFromMessage(message = '') {
  const cleaned = message.trim()
  if (!cleaned) return 'Project Overview'
  const lines = cleaned
    .split(/[\r\n]+/)
    .map((l) => l.trim())
    .filter(Boolean)
  const substantive =
    lines.find(
      (line) => !/^(hi|hello|hey|dear|greetings)\b[\s,!.]*$/i.test(line)
    ) || lines[0]
  if (/^(hi|hello|hey|dear|i'm|i am|we need|we want|looking for|can you)/i.test(substantive)) {
    return 'Project Overview'
  }
  const words = substantive.split(/\s+/).filter(Boolean).slice(0, 6)
  return words.length > 0 ? words.join(' ') : 'Project Overview'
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
  removeKey(STORAGE_KEYS.SESSION, false)
  writeJson(STORAGE_KEYS.SESSION, normalized, true)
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
  removeKey(STORAGE_KEYS.SESSION, false)
  writeJson(STORAGE_KEYS.SESSION, normalized, true)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}${normalized.userId}`, normalized)
  return normalized
}

export async function startGuestSession() {
  const freshGuestId = `guest_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`
  let remoteGuest = null
  if (adapters.auth?.startGuest) {
    try {
      remoteGuest = await adapters.auth.startGuest(freshGuestId)
    } catch {
      // Fall back to local guest session if Backend is offline
    }
  }
  const guestId = remoteGuest?.userId || freshGuestId
  const guestUser = createUserModel({
    userId: guestId,
    fullName: remoteGuest?.fullName || 'Guest',
    username: remoteGuest?.username || 'Guest',
    email: remoteGuest?.email || '',
    contactNumber: remoteGuest?.contactNumber || '',
    profilePicture: remoteGuest?.profilePicture || '',
    preferredLanguage: remoteGuest?.preferredLanguage || 'English',
    themePreference: remoteGuest?.themePreference || 'light',
    isGuest: true,
  })
  removeKey(STORAGE_KEYS.SESSION, false)
  removeKey(`${STORAGE_KEYS.USER_PREFIX}guest`, false)
  removeKey(`${STORAGE_KEYS.PROJECTS_PREFIX}guest`, false)
  writeJson(STORAGE_KEYS.SESSION, guestUser, true)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}${guestId}`, guestUser, true)
  return guestUser
}

export function getActiveSession() {
  // Never auto-restore a previous user's localStorage session after website close
  removeKey(STORAGE_KEYS.SESSION, false)
  const session = readJson(STORAGE_KEYS.SESSION, null, true)
  if (!session?.userId) {
    removeKey('clarivio_session_token', false)
    return null
  }
  return createUserModel(session)
}

export async function logoutSession() {
  const current = getActiveSession()
  if (adapters.auth?.logout) {
    try {
      await adapters.auth.logout()
    } catch {
      // Always clear local session even if Backend logout call fails
    }
  }
  removeKey(STORAGE_KEYS.SESSION, true)
  removeKey(STORAGE_KEYS.SESSION, false)
  removeKey('clarivio_session_token', true)
  removeKey('clarivio_session_token', false)
  if (current?.userId && isGuestUserId(current.userId)) {
    removeKey(`${STORAGE_KEYS.USER_PREFIX}${current.userId}`, true)
    removeKey(`${STORAGE_KEYS.PROJECTS_PREFIX}${current.userId}`, true)
  }
}

export async function updateUserProfile(userId, updates) {
  if (!userId) {
    throw new Error('No authenticated user session found.')
  }

  const useSessionOnly = isGuestUserId(userId)
  const current =
    readJson(`${STORAGE_KEYS.USER_PREFIX}${userId}`, null, useSessionOnly) ||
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
    writeJson(STORAGE_KEYS.SESSION, normalized, true)
    writeJson(`${STORAGE_KEYS.USER_PREFIX}${userId}`, normalized, useSessionOnly)
    return normalized
  }

  writeJson(STORAGE_KEYS.SESSION, nextUser, true)
  writeJson(`${STORAGE_KEYS.USER_PREFIX}${userId}`, nextUser, useSessionOnly)
  return nextUser
}

function readDeletedProjectIds(userId) {
  if (!userId || isGuestUserId(userId)) return new Set()
  const raw = readJson(`${STORAGE_KEYS.DELETED_PROJECTS_PREFIX}${userId}`, [], false)
  return new Set(Array.isArray(raw) ? raw.map(String) : [])
}

function recordDeletedProjectId(userId, projectId) {
  if (!userId || !projectId || isGuestUserId(userId)) return
  const next = Array.from(new Set([...readDeletedProjectIds(userId), String(projectId)]))
  writeJson(`${STORAGE_KEYS.DELETED_PROJECTS_PREFIX}${userId}`, next.slice(-100), false)
}

function stripInlineImageDataUrl(item) {
  if (!item || typeof item !== 'object') return item
  const copy = { ...item }
  if (typeof copy.imageDataUrl === 'string' && copy.imageDataUrl.startsWith('data:')) {
    copy.imageDataUrl = ''
  }
  if (typeof copy.imageUrl === 'string' && copy.imageUrl.startsWith('data:')) {
    copy.imageUrl = ''
  }
  if (typeof copy.thumbnailUrl === 'string' && copy.thumbnailUrl.startsWith('data:')) {
    copy.thumbnailUrl = ''
  }
  return copy
}

function compactProjectForStorage(project, { stripDataUrls = false } = {}) {
  if (!project || typeof project !== 'object') return project
  if (!stripDataUrls) return project
  const visualResources = project.visualResources
    ? {
        ...project.visualResources,
        moodboards: Array.isArray(project.visualResources.moodboards)
          ? project.visualResources.moodboards.map(stripInlineImageDataUrl)
          : [],
      }
    : project.visualResources
  return {
    ...project,
    visualResources,
  }
}

function writeProjectsToStorage(userId, projects, useSessionOnly) {
  if (typeof window === 'undefined' || !userId) return
  const key = `${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`
  const storage = useSessionOnly ? getSessionStorage() : window.localStorage
  if (!storage) return
  const scoped = projects.filter((project) => project.userId === userId)

  const tryWrite = (payload) => {
    const serialized = JSON.stringify(payload)
    if (!useSessionOnly && serialized.length > 2_400_000) {
      return false
    }
    try {
      storage.setItem(key, serialized)
      return true
    } catch {
      return false
    }
  }

  if (tryWrite(scoped)) return
  const compacted = scoped.map((p) => compactProjectForStorage(p, { stripDataUrls: true }))
  try {
    storage.setItem(key, JSON.stringify(compacted))
  } catch {
    // Keep as many recent projects as storage quota allows
    for (let limit = compacted.length - 1; limit >= 1; limit -= 1) {
      try {
        storage.setItem(key, JSON.stringify(compacted.slice(0, limit)))
        return
      } catch {
        // Continue trimming oldest entries
      }
    }
  }
}

function pickPreferredProjectRecord(a, b) {
  if (!a) return b
  if (!b) return a
  const aVer = Number(a.versionNumber) || 1
  const bVer = Number(b.versionNumber) || 1
  const aHasBrief = Boolean(a.projectBrief?.projectOverview?.projectDescription)
  const bHasBrief = Boolean(b.projectBrief?.projectOverview?.projectDescription)
  if (aHasBrief !== bHasBrief) return aHasBrief ? a : b
  if (aVer !== bVer) return aVer > bVer ? a : b
  const aTs = Date.parse(a.updatedAt || a.createdAt || '') || 0
  const bTs = Date.parse(b.updatedAt || b.createdAt || '') || 0
  if (aTs !== bTs) return aTs >= bTs ? a : b
  const aAiImgs = (a.visualResources?.moodboards || []).filter(
    (m) => m?.imageSource === 'ai_generated' || m?.imageSource === 'cached_ai'
  ).length
  const bAiImgs = (b.visualResources?.moodboards || []).filter(
    (m) => m?.imageSource === 'ai_generated' || m?.imageSource === 'cached_ai'
  ).length
  return bAiImgs > aAiImgs ? b : a
}

export async function fetchUserProjects(userId) {
  if (!userId) return []
  const useSessionOnly = isGuestUserId(userId)
  const storedRaw = readJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, [], useSessionOnly)
  const deletedIds = readDeletedProjectIds(userId)
  const cachedList = Array.isArray(storedRaw)
    ? storedRaw.filter(
        (project) => project.userId === userId && !deletedIds.has(String(project.projectId))
      )
    : []

  if (adapters.projects?.list) {
    try {
      const remoteProjects = await adapters.projects.list(userId)
      const remoteScoped = Array.isArray(remoteProjects)
        ? remoteProjects.filter(
            (p) => p.userId === userId && !deletedIds.has(String(p.projectId))
          )
        : []

      if (useSessionOnly) {
        writeProjectsToStorage(userId, remoteScoped, useSessionOnly)
        return remoteScoped
      }

      // Merge remote projects with browser-saved archive so ephemeral server DB resets
      // after logout/login never wipe previously completed project history.
      const mergedMap = new Map()
      for (const localItem of cachedList) {
        if (localItem?.projectId) mergedMap.set(localItem.projectId, localItem)
      }
      for (const remoteItem of remoteScoped) {
        if (!remoteItem?.projectId) continue
        const prev = mergedMap.get(remoteItem.projectId)
        mergedMap.set(remoteItem.projectId, pickPreferredProjectRecord(prev, remoteItem))
      }
      const mergedList = Array.from(mergedMap.values()).sort((a, b) => {
        const at = Date.parse(a.updatedAt || a.createdAt || '') || 0
        const bt = Date.parse(b.updatedAt || b.createdAt || '') || 0
        return bt - at
      })
      writeProjectsToStorage(userId, mergedList, false)
      return mergedList
    } catch {
      // Fall back to cached local projects when offline
    }
  }

  return cachedList
}

function persistUserProjects(userId, projects) {
  const useSessionOnly = isGuestUserId(userId)
  const scoped = projects.filter((project) => project.userId === userId)
  writeProjectsToStorage(userId, scoped, useSessionOnly)
  return scoped
}

async function syncProjectRecord(updatedProject) {
  if (!adapters.projects?.update) return
  try {
    await adapters.projects.update(updatedProject)
  } catch (err) {
    if (err?.status !== 404) {
      throw err
    }
  }
}

function upsertCachedProject(userId, updatedProject) {
  if (!userId || !updatedProject?.projectId) return
  const useSessionOnly = isGuestUserId(userId)
  const stored = readJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, [], useSessionOnly)
  const list = Array.isArray(stored)
    ? stored.filter((project) => project.userId === userId)
    : []
  const exists = list.some((p) => p.projectId === updatedProject.projectId)
  const next = exists
    ? list.map((p) => (p.projectId === updatedProject.projectId ? updatedProject : p))
    : [updatedProject, ...list]
  persistUserProjects(userId, next)
}

export async function cancelActiveAiJob(jobId) {
  if (!jobId || !adapters.aiAgent?.cancelJob) return null
  return adapters.aiAgent.cancelJob(jobId)
}

export async function createProjectRequest(
  {
    userId,
    originalClientMessage,
    attachments = [],
  },
  { onProgress = null, onError = null, signal = null } = {}
) {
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

  let latestRecord = record
  if (adapters.aiAgent?.analyzeRequest) {
    const aiResult = await adapters.aiAgent.analyzeRequest(record, {
      resolveOnStage: 'project_brief',
      signal,
      onError,
      onProgress: (partialProject, jobMeta) => {
        if (!partialProject) {
          onProgress?.(null, jobMeta)
          return
        }
        latestRecord = {
          ...latestRecord,
          ...partialProject,
          updatedAt: partialProject.updatedAt || new Date().toISOString(),
        }
        upsertCachedProject(userId, latestRecord)
        onProgress?.(latestRecord, jobMeta)
      },
    })
    record = {
      ...latestRecord,
      ...aiResult,
      updatedAt: aiResult?.updatedAt || new Date().toISOString(),
    }
  }

  upsertCachedProject(userId, record)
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

  await syncProjectRecord(updatedProject)

  const existing = await fetchUserProjects(userId)
  persistUserProjects(
    userId,
    existing.map((p) =>
      p.projectId === updatedProject.projectId ? updatedProject : p
    )
  )
  return updatedProject
}

async function getProjectsForMutation(userId) {
  const useSessionOnly = isGuestUserId(userId)
  const cached = readJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, [], useSessionOnly)
  if (Array.isArray(cached) && cached.length > 0) {
    return cached.filter((project) => project.userId === userId)
  }
  return fetchUserProjects(userId)
}

export async function toggleProjectChecklistItem(
  userId,
  projectId,
  itemId,
  field = 'completed'
) {
  let existing = await getProjectsForMutation(userId)
  let targetProject = existing.find(
    (project) => project.projectId === projectId && project.userId === userId
  )
  if (!targetProject) {
    existing = await fetchUserProjects(userId)
    targetProject = existing.find(
      (project) => project.projectId === projectId && project.userId === userId
    )
  }
  if (!targetProject) {
    throw new Error('Project not found for this user.')
  }

  const targetItem = targetProject.questionsAndChecklist.deliverablesChecklist.find(
    (item) => item.id === itemId
  )
  if (!targetItem) {
    throw new Error('Checklist item not found.')
  }

  const nextCompleted =
    field === 'clientConfirmed'
      ? Boolean(targetItem.completed)
      : !targetItem.completed
  const nextClientConfirmed =
    field === 'clientConfirmed'
      ? !targetItem.clientConfirmed
      : Boolean(targetItem.clientConfirmed)

  let updatedProject = null
  const nextProjects = existing.map((project) => {
    if (project.projectId !== projectId || project.userId !== userId) {
      return project
    }

    const nextChecklist = project.questionsAndChecklist.deliverablesChecklist.map(
      (item) =>
        item.id === itemId
          ? {
              ...item,
              completed: nextCompleted,
              freelancerCompleted: nextCompleted,
              clientConfirmed: nextClientConfirmed,
              origin: nextClientConfirmed ? 'client_confirmed' : item.origin,
            }
          : item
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

  if (adapters.aiAgent?.updateDeliverableStatus) {
    try {
      await adapters.aiAgent.updateDeliverableStatus({
        projectId,
        deliverableId: itemId,
        clientConfirmed: nextClientConfirmed,
        freelancerCompleted: nextCompleted,
      })
    } catch (err) {
      if (err?.status === 404 && adapters.aiAgent?.saveChecklist && updatedProject) {
        await adapters.aiAgent.saveChecklist(
          projectId,
          updatedProject.questionsAndChecklist.deliverablesChecklist
        )
      } else if (err?.status !== 404) {
        throw err
      }
    }
  }

  await syncProjectRecord(updatedProject)

  persistUserProjects(userId, nextProjects)
  return updatedProject
}

export async function sendProjectFollowUp(
  userId,
  project,
  followUpMessage,
  { onProgress = null, onError = null, signal = null } = {}
) {
  const trimmed = followUpMessage?.trim()
  if (!trimmed) {
    throw new Error('Please enter a follow-up client message.')
  }
  if (!adapters.aiAgent?.sendFollowUp) {
    throw new Error('Backend follow-up AI adapter is not configured.')
  }

  let latestRecord = project
  const aiResult = await adapters.aiAgent.sendFollowUp(project, trimmed, {
    resolveOnStage: 'project_brief',
    signal,
    onError,
    onProgress: (partialProject, jobMeta) => {
      if (!partialProject) {
        onProgress?.(null, jobMeta)
        return
      }
      latestRecord = {
        ...latestRecord,
        ...partialProject,
        updatedAt: partialProject.updatedAt || new Date().toISOString(),
      }
      upsertCachedProject(userId, latestRecord)
      onProgress?.(latestRecord, jobMeta)
    },
  })
  const updatedProject = {
    ...latestRecord,
    ...aiResult,
    updatedAt: aiResult.updatedAt || new Date().toISOString(),
  }

  upsertCachedProject(userId, updatedProject)
  return updatedProject
}

export async function loadMoreProjectDesigns(
  userId,
  project,
  count = 5,
  { onProgress = null, onError = null, signal = null } = {}
) {
  if (!adapters.aiAgent?.showMoreDesigns) {
    throw new Error('Show More Designs AI adapter is not configured.')
  }

  let latestRecord = project
  const result = await adapters.aiAgent.showMoreDesigns(
    project.projectId,
    count,
    {
      resolveOnStage: 'visual_specs',
      signal,
      onError,
      onProgress: (partialDesign, jobMeta) => {
        if (!partialDesign?.visualResources) {
          onProgress?.(null, jobMeta)
          return
        }
        latestRecord = {
          ...latestRecord,
          updatedAt: new Date().toISOString(),
          visualResources: partialDesign.visualResources,
        }
        upsertCachedProject(userId, latestRecord)
        onProgress?.(latestRecord, jobMeta)
      },
    }
  )
  const updatedProject = {
    ...latestRecord,
    updatedAt: new Date().toISOString(),
    visualResources: result.visualResources,
  }

  upsertCachedProject(userId, updatedProject)
  return updatedProject
}

export async function performDesignConceptAction(userId, project, actionPayload) {
  if (!adapters.aiAgent?.designConceptAction) {
    throw new Error('Design action AI adapter is not configured.')
  }

  const result = await adapters.aiAgent.designConceptAction({
    project_id: project.projectId,
    ...actionPayload,
  })
  const updatedProject = {
    ...project,
    updatedAt: new Date().toISOString(),
    visualResources: result.visualResources,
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

export async function submitProjectClarifications(
  userId,
  project,
  answers,
  reanalyze = true,
  { onProgress = null, onError = null, signal = null } = {}
) {
  if (!adapters.aiAgent?.submitClarifications) {
    throw new Error('Clarifications AI adapter is not configured.')
  }

  let latestRecord = project
  const result = await adapters.aiAgent.submitClarifications(
    {
      projectId: project.projectId,
      userId,
      answers,
      reanalyze,
    },
    {
      resolveOnStage: reanalyze ? 'project_brief' : null,
      signal,
      onError,
      onProgress: (partialRes, jobMeta) => {
        if (!partialRes?.updatedProject) {
          onProgress?.(null, jobMeta)
          return
        }
        latestRecord = {
          ...latestRecord,
          ...partialRes.updatedProject,
          updatedAt:
            partialRes.updatedProject.updatedAt || new Date().toISOString(),
        }
        upsertCachedProject(userId, latestRecord)
        onProgress?.(latestRecord, jobMeta)
      },
    }
  )

  if (!result?.updatedProject) {
    return latestRecord
  }

  const updatedProject = {
    ...latestRecord,
    ...result.updatedProject,
    updatedAt: result.updatedProject.updatedAt || new Date().toISOString(),
  }

  upsertCachedProject(userId, updatedProject)
  return updatedProject
}

export async function retryProjectDesignImage(userId, project, conceptId) {
  if (!adapters.aiAgent?.retryDesignImage) {
    throw new Error('Retry image service is not configured.')
  }
  const result = await adapters.aiAgent.retryDesignImage(project.projectId, conceptId)
  const updatedProject = {
    ...project,
    updatedAt: new Date().toISOString(),
    visualResources: result.visualResources,
  }
  upsertCachedProject(userId, updatedProject)
  return updatedProject
}

export async function addProjectChecklistItem(
  userId,
  projectId,
  { title, description = '' }
) {
  const cleanedTitle = title?.trim()
  if (!cleanedTitle) {
    throw new Error('Enter a deliverable title first.')
  }
  let existing = await getProjectsForMutation(userId)
  if (!existing.some((p) => p.projectId === projectId && p.userId === userId)) {
    existing = await fetchUserProjects(userId)
  }
  let updatedProject = null
  let nextChecklistForBackend = null

  const nextProjects = existing.map((project) => {
    if (project.projectId !== projectId || project.userId !== userId) {
      return project
    }
    const newItem = {
      id: `custom_${Date.now()}`,
      title: cleanedTitle,
      text: cleanedTitle,
      description: description.trim(),
      category: 'custom',
      clientConfirmed: false,
      freelancerCompleted: false,
      completed: false,
      origin: 'user_custom',
    }
    const nextChecklist = [
      ...(project.questionsAndChecklist?.deliverablesChecklist || []),
      newItem,
    ]
    nextChecklistForBackend = nextChecklist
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
  if (adapters.aiAgent?.saveChecklist && nextChecklistForBackend) {
    await adapters.aiAgent.saveChecklist(projectId, nextChecklistForBackend)
  }
  persistUserProjects(userId, nextProjects)
  return updatedProject
}

export async function exportDesignConceptBundle(projectId, conceptId) {
  if (!adapters.aiAgent?.exportDesignConcept) {
    throw new Error('Design export adapter is not configured.')
  }
  return adapters.aiAgent.exportDesignConcept(projectId, conceptId)
}

export async function fetchProjectVersionHistory(projectId) {
  if (!adapters.aiAgent?.getProjectHistory) {
    return null
  }
  return adapters.aiAgent.getProjectHistory(projectId)
}

export async function fetchProjectReportVersion(
  projectId,
  version,
  existingProject = {}
) {
  if (!adapters.aiAgent?.getReportVersion) {
    return null
  }
  return adapters.aiAgent.getReportVersion(projectId, version, existingProject)
}

export async function sendProjectFollowUpRequest(
  userId,
  project,
  followUpMessage,
  { onProgress = null, onError = null, signal = null } = {}
) {
  const trimmed = followUpMessage?.trim()
  if (!trimmed) {
    throw new Error('Please paste or enter a new client request before submitting.')
  }
  if (!adapters.aiAgent?.sendFollowUp) {
    throw new Error('Follow-up AI re-analysis adapter is not configured.')
  }

  let latestRecord = project
  const aiResult = await adapters.aiAgent.sendFollowUp(project, trimmed, {
    resolveOnStage: 'project_brief',
    signal,
    onError,
    onProgress: (partialProject, jobMeta) => {
      if (!partialProject) {
        onProgress?.(null, jobMeta)
        return
      }
      latestRecord = {
        ...latestRecord,
        ...partialProject,
        updatedAt: partialProject.updatedAt || new Date().toISOString(),
      }
      upsertCachedProject(userId, latestRecord)
      onProgress?.(latestRecord, jobMeta)
    },
  })

  const updatedProject = {
    ...latestRecord,
    ...aiResult,
    updatedAt: aiResult.updatedAt || new Date().toISOString(),
  }
  upsertCachedProject(userId, updatedProject)
  return updatedProject
}

export function removeCachedProjectEntry(userId, projectId) {
  if (!userId || !projectId) return []
  recordDeletedProjectId(userId, projectId)
  const useSessionOnly = isGuestUserId(userId)
  const stored = readJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, [], useSessionOnly)
  if (!Array.isArray(stored)) return []
  return persistUserProjects(
    userId,
    stored.filter((project) => project.projectId !== projectId)
  )
}

export function mutateCachedProjectEntry(userId, projectId, updater) {
  if (!userId || !projectId || typeof updater !== 'function') return null
  const useSessionOnly = isGuestUserId(userId)
  const stored = readJson(`${STORAGE_KEYS.PROJECTS_PREFIX}${userId}`, [], useSessionOnly)
  if (!Array.isArray(stored)) return null
  let updatedItem = null
  const nextList = stored.map((project) => {
    if (project.projectId !== projectId) return project
    updatedItem = updater(project)
    return updatedItem
  })
  if (updatedItem) {
    persistUserProjects(userId, nextList)
  }
  return updatedItem
}

export async function deleteUserProject(userId, projectId) {
  if (!userId || !projectId) {
    throw new Error('Project ID and user ID are required to delete a project.')
  }

  if (adapters.projects?.remove) {
    try {
      await adapters.projects.remove(userId, projectId)
    } catch (err) {
      if (err?.status !== 404) {
        throw err
      }
    }
  }

  removeCachedProjectEntry(userId, projectId)
}

export async function reanalyzeUserProject(
  userId,
  project,
  { onProgress = null, onError = null, signal = null } = {}
) {
  if (!adapters.aiAgent?.reanalyzeProject) {
    throw new Error('Full project re-analysis service is not configured.')
  }
  let latestRecord = project
  const aiResult = await adapters.aiAgent.reanalyzeProject(project, {
    preserveUserEdits: true,
    generateImages: true,
    resolveOnStage: 'project_brief',
    signal,
    onError,
    onProgress: (partialProject, jobMeta) => {
      if (!partialProject) {
        onProgress?.(null, jobMeta)
        return
      }
      latestRecord = {
        ...latestRecord,
        ...partialProject,
        updatedAt: partialProject.updatedAt || new Date().toISOString(),
      }
      upsertCachedProject(userId, latestRecord)
      onProgress?.(latestRecord, jobMeta)
    },
  })
  const updatedProject = {
    ...latestRecord,
    ...aiResult,
    updatedAt: aiResult.updatedAt || new Date().toISOString(),
  }
  upsertCachedProject(userId, updatedProject)
  return updatedProject
}

export async function refreshProjectSection(userId, project, section) {
  if (!adapters.aiAgent?.refreshSection) {
    throw new Error('Section refresh service is not configured.')
  }
  const updatedProject = await adapters.aiAgent.refreshSection(project, section, {
    preserveUserEdits: true,
    generateImages: section === 'visual_resources',
  })
  const merged = {
    ...project,
    ...updatedProject,
    updatedAt: updatedProject.updatedAt || new Date().toISOString(),
  }
  upsertCachedProject(userId, merged)
  return merged
}

export async function saveProjectBriefUpdates(
  userId,
  projectId,
  nextBrief,
  markCompleted = true
) {
  let existing = await getProjectsForMutation(userId)
  if (!existing.some((p) => p.projectId === projectId && p.userId === userId)) {
    existing = await fetchUserProjects(userId)
  }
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
      projectBrief: nextBrief,
    }
    return updatedProject
  })

  if (!updatedProject) {
    throw new Error('Project not found for this user.')
  }

  if (adapters.projects?.saveBrief) {
    try {
      await adapters.projects.saveBrief(projectId, nextBrief)
    } catch (err) {
      if (err?.status !== 404) {
        throw err
      }
    }
  }

  await syncProjectRecord(updatedProject)

  persistUserProjects(userId, nextProjects)
  return updatedProject
}
