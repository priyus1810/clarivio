import { useEffect, useRef, useState } from 'react'
import { AppLayout } from './components/layout/AppLayout'
import { ErrorBoundary } from './components/common/ErrorBoundary'
import { ProfileModal } from './components/modals/ProfileModal'
import { ThemeProvider } from './context/ThemeContext'
import { useTheme } from './context/useTheme'
import { NAV_ITEMS, PUBLIC_PAGES } from './data/navigation'
import { AuthPage } from './pages/AuthPage'
import { ClarityHubPage } from './pages/ClarityHubPage'
import { DashboardPage } from './pages/DashboardPage'
import { HistoryPage } from './pages/HistoryPage'
import { HomePage } from './pages/HomePage'
import { NewRequestPage } from './pages/NewRequestPage'
import { ProjectBriefPage } from './pages/ProjectBriefPage'
import { QuestionsChecklistPage } from './pages/QuestionsChecklistPage'
import { SettingsPage } from './pages/SettingsPage'
import { VisualResourcePage } from './pages/VisualResourcePage'
import {
  addProjectChecklistItem,
  cancelActiveAiJob,
  createProjectRequest,
  exportDesignConceptBundle,
  fetchProjectReportVersion,
  fetchProjectVersionHistory,
  fetchUserProjects,
  getActiveSession,
  loadMoreProjectDesigns,
  loginWithBackend,
  logoutSession,
  performDesignConceptAction,
  reanalyzeUserProject,
  refreshProjectSection,
  retryProjectDesignImage,
  saveProjectBriefUpdates,
  signUpWithBackend,
  startGuestSession,
  submitProjectClarifications,
  toggleProjectChecklistItem,
  updateUserProfile,
} from './services/clarivioService'
import { clarivioSettingsApi } from './services/backendAdapter'
import {
  activateSubmittedRequestState,
  createInitialWorkspaceState,
  openHistoryProjectState,
  reconcileLoadedProjects,
  resolveWorkspaceViews,
  startFreshWorkspaceState,
} from './utils/workspaceState'

function ClarivioShell() {
  const { setTheme, setAppearance } = useTheme()
  const [user, setUser] = useState(() => getActiveSession())
  const [activePageId, setActivePageId] = useState(() =>
    getActiveSession() ? 'dashboard' : PUBLIC_PAGES.HOME
  )
  const [authMode, setAuthMode] = useState('login')
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false)
  const [projects, setProjects] = useState([])
  // Keep freshly started active requests strictly separate from saved History records
  const [workspaceState, setWorkspaceState] = useState(() =>
    createInitialWorkspaceState()
  )
  const [isLoadingProjects, setIsLoadingProjects] = useState(false)
  const [jobStatusByProject, setJobStatusByProject] = useState({})
  const [reanalyzingByProject, setReanalyzingByProject] = useState({})
  const [reanalyzeErrorByProject, setReanalyzeErrorByProject] = useState({})
  const [refreshingByProject, setRefreshingByProject] = useState({})
  const [sectionErrorByProject, setSectionErrorByProject] = useState({})
  const [notification, setNotification] = useState(null)
  const sessionAbortRef = useRef(new AbortController())
  const activeJobIdsRef = useRef(new Set())
  const inFlightRefreshKeysRef = useRef(new Set())
  const activeRequestIdRef = useRef(null)
  const openedHistoryProjectIdRef = useRef(null)

  const {
    activeRequestId,
    openedHistoryProjectId,
    workspaceResetKey,
    dashboardResetKey,
  } = workspaceState

  useEffect(() => {
    activeRequestIdRef.current = activeRequestId
  }, [activeRequestId])

  useEffect(() => {
    openedHistoryProjectIdRef.current = openedHistoryProjectId
  }, [openedHistoryProjectId])

  const abortActiveBackgroundJobs = () => {
    sessionAbortRef.current.abort()
    sessionAbortRef.current = new AbortController()
    const runningIds = Array.from(activeJobIdsRef.current)
    activeJobIdsRef.current.clear()
    runningIds.forEach((jobId) => {
      void cancelActiveAiJob(jobId)
    })
    setJobStatusByProject({})
  }

  const makeProgressiveHandlers = (
    projectIdFallback,
    completionMessage = 'All analysis pages and visual previews are ready.'
  ) => {
    const capturedUserId = user?.userId
    let notifiedCompleted = false
    return {
      signal: sessionAbortRef.current.signal,
      onProgress: (updatedProject, jobMeta) => {
        if (sessionAbortRef.current.signal.aborted) return
        const targetPid =
          updatedProject?.projectId || jobMeta?.projectId || projectIdFallback
        if (jobMeta?.jobId) {
          if (
            jobMeta.status === 'completed' ||
            jobMeta.status === 'failed' ||
            jobMeta.status === 'cancelled'
          ) {
            activeJobIdsRef.current.delete(jobMeta.jobId)
          } else {
            activeJobIdsRef.current.add(jobMeta.jobId)
          }
        }
        if (targetPid && jobMeta) {
          setJobStatusByProject((prev) => ({
            ...prev,
            [targetPid]: jobMeta,
          }))
        }
        if (updatedProject && updatedProject.userId === capturedUserId) {
          setProjects((prev) => {
            const exists = prev.some(
              (p) => p.projectId === updatedProject.projectId
            )
            return exists
              ? prev.map((p) =>
                  p.projectId === updatedProject.projectId ? updatedProject : p
                )
              : [updatedProject, ...prev]
          })
        }
        if (jobMeta?.status === 'completed' && !notifiedCompleted) {
          notifiedCompleted = true
          if (
            !targetPid ||
            activeRequestIdRef.current === targetPid ||
            openedHistoryProjectIdRef.current === targetPid
          ) {
            showNotification('success', completionMessage)
          }
        }
      },
      onError: (err, jobMeta) => {
        if (sessionAbortRef.current.signal.aborted) return
        if (jobMeta?.jobId) {
          activeJobIdsRef.current.delete(jobMeta.jobId)
        }
        const targetPid = jobMeta?.projectId || projectIdFallback
        if (targetPid) {
          setJobStatusByProject((prev) => {
            const next = { ...prev }
            delete next[targetPid]
            return next
          })
        }
        if (
          !targetPid ||
          activeRequestIdRef.current === targetPid ||
          openedHistoryProjectIdRef.current === targetPid
        ) {
          showNotification(
            'error',
            err?.message || 'Background update failed.'
          )
        }
      },
    }
  }

  const showNotification = (type, message) => {
    setNotification({ type, message })
    window.setTimeout(() => {
      setNotification((prev) =>
        prev?.message === message ? null : prev
      )
    }, 3000)
  }

  useEffect(() => {
    let ignore = false
    async function loadProjects() {
      if (!user?.userId) {
        setProjects([])
        setWorkspaceState((prev) => startFreshWorkspaceState(prev))
        return
      }
      setProjects([])
      setIsLoadingProjects(true)
      try {
        const [list, prefs] = await Promise.all([
          fetchUserProjects(user.userId),
          clarivioSettingsApi.getPreferences(user.userId).catch(() => null),
        ])
        if (!ignore) {
          setProjects(list)
          setWorkspaceState((prev) => reconcileLoadedProjects(prev, list))
          if (prefs?.appearance) {
            setAppearance(prefs.appearance)
          }
        }
      } catch (err) {
        if (!ignore) {
          showNotification(
            'error',
            err?.message || 'Unable to load user projects.'
          )
        }
      } finally {
        if (!ignore) {
          setIsLoadingProjects(false)
        }
      }
    }
    loadProjects()
    return () => {
      ignore = true
    }
  }, [user?.userId, setAppearance])

  const {
    workspaceProject,
  } = resolveWorkspaceViews(projects, workspaceState)
  const workspaceProjectJob = workspaceProject?.projectId
    ? jobStatusByProject[workspaceProject.projectId] ?? null
    : null

  const startFreshRequest = (targetPage = 'new-request') => {
    activeRequestIdRef.current = null
    openedHistoryProjectIdRef.current = null
    setWorkspaceState((prev) => startFreshWorkspaceState(prev))
    setNotification(null)
    setActivePageId(targetPage)
  }

  const handleSelectNavItem = (itemId) => {
    if (itemId === 'new-request') {
      startFreshRequest('new-request')
      return
    }
    setActivePageId(itemId)
  }

  const applyAuthenticatedUser = (nextUser) => {
    if (user?.userId && user.userId !== nextUser.userId) {
      abortActiveBackgroundJobs()
    }
    activeRequestIdRef.current = null
    openedHistoryProjectIdRef.current = null
    setIsProfileModalOpen(false)
    setProjects([])
    setWorkspaceState((prev) => startFreshWorkspaceState(prev))
    setNotification(null)
    setUser(nextUser)
    if (
      nextUser.themePreference === 'light' ||
      nextUser.themePreference === 'dark' ||
      nextUser.themePreference === 'system'
    ) {
      setTheme(nextUser.themePreference)
    }
    setActivePageId('dashboard')
  }

  const handleNavigateAuth = (mode) => {
    setAuthMode(mode)
    setActivePageId(PUBLIC_PAGES.AUTH)
  }

  const handleLogin = async (credentials) => {
    const authedUser = await loginWithBackend(credentials)
    applyAuthenticatedUser(authedUser)
  }

  const handleSignUp = async (payload) => {
    const createdUser = await signUpWithBackend(payload)
    applyAuthenticatedUser(createdUser)
  }

  const handleContinueAsGuest = async () => {
    const guestUser = await startGuestSession()
    applyAuthenticatedUser(guestUser)
  }

  const handleLogOut = async () => {
    abortActiveBackgroundJobs()
    await logoutSession()
    activeRequestIdRef.current = null
    openedHistoryProjectIdRef.current = null
    setUser(null)
    setProjects([])
    setWorkspaceState((prev) => startFreshWorkspaceState(prev))
    setNotification(null)
    setActivePageId(PUBLIC_PAGES.HOME)
  }

  const handleSubmitRequest = async ({ originalClientMessage, attachments }) => {
    const created = await createProjectRequest(
      {
        userId: user?.userId,
        originalClientMessage,
        attachments,
      },
      makeProgressiveHandlers(
        null,
        'All analysis pages and visual design previews are ready.'
      )
    )
    setProjects((prev) => {
      const exists = prev.some((p) => p.projectId === created.projectId)
      return exists
        ? prev.map((p) => (p.projectId === created.projectId ? created : p))
        : [created, ...prev]
    })
    activeRequestIdRef.current = created.projectId
    openedHistoryProjectIdRef.current = null
    setWorkspaceState((prev) =>
      activateSubmittedRequestState(prev, created.projectId)
    )
    setActivePageId('new-request')
    showNotification(
      'success',
      created.projectBrief?.projectOverview?.projectDescription
        ? 'Analysis ready — full project breakdown loaded.'
        : 'Initial requirement breakdown ready — refining full analysis in background.'
    )
  }

  const handleToggleChecklistItem = async (
    projectId,
    itemId,
    field = 'completed'
  ) => {
    try {
      const updated = await toggleProjectChecklistItem(
        user?.userId,
        projectId,
        itemId,
        field
      )
      setProjects((prev) =>
        prev.map((p) => (p.projectId === updated.projectId ? updated : p))
      )
    } catch (err) {
      showNotification(
        'error',
        err?.message || 'Unable to update checklist item.'
      )
    }
  }

  const handleShowMoreDesigns = async (project, count = 5) => {
    const updated = await loadMoreProjectDesigns(
      user?.userId,
      project,
      count,
      makeProgressiveHandlers(
        project.projectId,
        'All 5 additional preview images are ready.'
      )
    )
    setProjects((prev) =>
      prev.map((p) => (p.projectId === updated.projectId ? updated : p))
    )
    showNotification(
      'success',
      'Added 5 new visual concept specs — generating preview images in background.'
    )
  }

  const handleRetryDesignImage = async (project, conceptId) => {
    const updated = await retryProjectDesignImage(
      user?.userId,
      project,
      conceptId
    )
    setProjects((prev) =>
      prev.map((p) => (p.projectId === updated.projectId ? updated : p))
    )
    return updated
  }

  const handleAddChecklistItem = async (projectId, item) => {
    const updated = await addProjectChecklistItem(
      user?.userId,
      projectId,
      item
    )
    setProjects((prev) =>
      prev.map((p) => (p.projectId === updated.projectId ? updated : p))
    )
    showNotification('success', 'Deliverable added to checklist.')
  }

  const handleDesignConceptAction = async (project, actionPayload) => {
    const updated = await performDesignConceptAction(
      user?.userId,
      project,
      actionPayload
    )
    setProjects((prev) =>
      prev.map((p) => (p.projectId === updated.projectId ? updated : p))
    )
  }

  const handleSubmitClarifications = async (
    project,
    answers,
    reanalyze = true
  ) => {
    const updated = await submitProjectClarifications(
      user?.userId,
      project,
      answers,
      reanalyze,
      makeProgressiveHandlers(
        project.projectId,
        'Clarifications re-analysis complete across all pages.'
      )
    )
    setProjects((prev) =>
      prev.map((p) => (p.projectId === updated.projectId ? updated : p))
    )
    showNotification(
      'success',
      `Clarifications saved (v${updated.versionNumber || 1}.0).`
    )
  }

  const handleOpenInWorkspace = (projectId) => {
    // Open historical records at New Request (AI summary & classification)
    // while Sidebar New Request / page refresh still resets to a clean intake state
    openedHistoryProjectIdRef.current = projectId
    setWorkspaceState((prev) => openHistoryProjectState(prev, projectId))
    setActivePageId('new-request')
  }

  const handleSaveBrief = async (projectId, nextBrief) => {
    const updated = await saveProjectBriefUpdates(
      user?.userId,
      projectId,
      nextBrief,
      true
    )
    setProjects((prev) =>
      prev.map((p) => (p.projectId === updated.projectId ? updated : p))
    )
    showNotification('success', 'Project Brief saved.')
  }

  const handleReanalyzeProject = async (project) => {
    const pid = project?.projectId
    if (!pid) return
    const lockKey = `full:${pid}`
    if (inFlightRefreshKeysRef.current.has(lockKey)) return
    inFlightRefreshKeysRef.current.add(lockKey)
    setReanalyzingByProject((prev) => ({ ...prev, [pid]: true }))
    setReanalyzeErrorByProject((prev) => ({ ...prev, [pid]: '' }))
    try {
      const updated = await reanalyzeUserProject(
        user?.userId,
        project,
        makeProgressiveHandlers(
          pid,
          'Entire project re-analysed into a new saved version.'
        )
      )
      setProjects((prev) =>
        prev.map((p) => (p.projectId === updated.projectId ? updated : p))
      )
      showNotification(
        'success',
        `Project re-analysed (v${updated.versionNumber || 1}.0 saved in History).`
      )
    } catch (err) {
      const msg = err?.message || 'Unable to re-analyse entire project.'
      setReanalyzeErrorByProject((prev) => ({ ...prev, [pid]: msg }))
      showNotification('error', msg)
    } finally {
      inFlightRefreshKeysRef.current.delete(lockKey)
      setReanalyzingByProject((prev) => ({ ...prev, [pid]: false }))
    }
  }

  const handleRefreshSection = async (project, section) => {
    const pid = project?.projectId
    if (!pid || !section) return
    const fullKey = `full:${pid}`
    const secKey = `${pid}:${section}`
    if (
      inFlightRefreshKeysRef.current.has(fullKey) ||
      inFlightRefreshKeysRef.current.has(secKey)
    ) {
      return
    }
    inFlightRefreshKeysRef.current.add(secKey)
    setRefreshingByProject((prev) => ({
      ...prev,
      [pid]: { ...(prev[pid] || {}), [section]: true },
    }))
    setSectionErrorByProject((prev) => ({
      ...prev,
      [pid]: { ...(prev[pid] || {}), [section]: '' },
    }))
    try {
      const updated = await refreshProjectSection(user?.userId, project, section)
      setProjects((prev) =>
        prev.map((p) => (p.projectId === updated.projectId ? updated : p))
      )
      showNotification('success', 'Section updated.')
    } catch (err) {
      const msg = err?.message || 'Unable to refresh section.'
      setSectionErrorByProject((prev) => ({
        ...prev,
        [pid]: { ...(prev[pid] || {}), [section]: msg },
      }))
      showNotification('error', msg)
    } finally {
      inFlightRefreshKeysRef.current.delete(secKey)
      setRefreshingByProject((prev) => ({
        ...prev,
        [pid]: { ...(prev[pid] || {}), [section]: false },
      }))
    }
  }

  const handleUpdateUser = async (updates) => {
    const updatedUser = await updateUserProfile(user?.userId, updates)
    setUser(updatedUser)
    showNotification('success', 'Profile updated.')
  }

  if (activePageId === PUBLIC_PAGES.HOME || !user) {
    if (activePageId === PUBLIC_PAGES.AUTH) {
      return (
        <AuthPage
          key={authMode}
          initialMode={authMode}
          onBackHome={() => setActivePageId(PUBLIC_PAGES.HOME)}
          onLogin={handleLogin}
          onSignUp={handleSignUp}
          onContinueAsGuest={handleContinueAsGuest}
        />
      )
    }
    if (activePageId === PUBLIC_PAGES.SETTINGS) {
      return (
        <div className="min-h-dvh bg-ivory text-ink">
          <header className="mx-auto flex w-full max-w-6xl items-center justify-between border-b border-line px-6 py-4 sm:px-10">
            <button
              type="button"
              onClick={() => setActivePageId(PUBLIC_PAGES.HOME)}
              className="rounded-full border border-line-strong bg-offwhite px-4 py-1.5 text-sm font-medium text-ink transition-colors hover:bg-champagne"
            >
              &larr; Back to Home
            </button>
            <button
              type="button"
              onClick={() => handleNavigateAuth('login')}
              className="rounded-full bg-burgundy px-5 py-2 text-sm font-medium text-burgundy-contrast transition-colors hover:bg-burgundy-hover"
            >
              Log In
            </button>
          </header>
          <main className="mx-auto w-full max-w-6xl px-6 py-8 sm:px-10">
            <SettingsPage
              user={null}
              initialTab="appearance"
              onNavigateAuth={handleNavigateAuth}
              onNotify={showNotification}
            />
          </main>
        </div>
      )
    }
    return (
      <HomePage
        onNavigateAuth={handleNavigateAuth}
        onOpenSettings={() => setActivePageId(PUBLIC_PAGES.SETTINGS)}
      />
    )
  }

  const activePid = workspaceProject?.projectId || ''
  const isReanalyzingActive = Boolean(activePid && reanalyzingByProject[activePid])
  const reanalyzeErrorActive = activePid ? reanalyzeErrorByProject[activePid] || '' : ''
  const activeRefreshingSections = activePid ? refreshingByProject[activePid] || {} : {}
  const activeSectionErrors = activePid ? sectionErrorByProject[activePid] || {} : {}

  const renderWorkspacePage = () => {
    switch (activePageId) {
      case 'dashboard':
        return (
          <DashboardPage
            key={`${user.userId}-${dashboardResetKey}`}
            user={user}
            onSubmitRequest={handleSubmitRequest}
          />
        )
      case 'new-request':
        return (
          <NewRequestPage
            key={`${workspaceProject?.projectId ?? 'empty-new-request'}-${workspaceResetKey}`}
            project={workspaceProject}
            isAnalyzing={
              workspaceProjectJob?.jobType === 'analyze' &&
              workspaceProjectJob?.status !== 'completed' &&
              !workspaceProject?.analysis?.aiAnalysis?.summary
            }
            jobProgress={workspaceProjectJob}
            isReanalyzingProject={isReanalyzingActive}
            reanalyzeError={reanalyzeErrorActive}
            onReanalyzeProject={() => handleReanalyzeProject(workspaceProject)}
            refreshingSections={activeRefreshingSections}
            sectionErrors={activeSectionErrors}
            onRefreshSection={(sec) => handleRefreshSection(workspaceProject, sec)}
            onPrevious={() => setActivePageId('dashboard')}
            onNext={() => setActivePageId('clarity-hub')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'clarity-hub':
        return (
          <ClarityHubPage
            key={`${workspaceProject?.projectId ?? 'empty-clarity'}-${workspaceResetKey}`}
            project={workspaceProject}
            jobProgress={workspaceProjectJob}
            isReanalyzingProject={isReanalyzingActive}
            refreshingSections={activeRefreshingSections}
            sectionErrors={activeSectionErrors}
            onRefreshSection={(sec) => handleRefreshSection(workspaceProject, sec)}
            onPrevious={() => setActivePageId('new-request')}
            onNext={() => setActivePageId('visual-resource')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'visual-resource':
        return (
          <VisualResourcePage
            key={`${workspaceProject?.projectId ?? 'empty-visual'}-${workspaceResetKey}`}
            project={workspaceProject}
            jobProgress={workspaceProjectJob}
            isReanalyzingProject={isReanalyzingActive}
            refreshingSections={activeRefreshingSections}
            sectionErrors={activeSectionErrors}
            onRefreshSection={(sec) => handleRefreshSection(workspaceProject, sec)}
            onShowMoreDesigns={handleShowMoreDesigns}
            onRetryDesignImage={handleRetryDesignImage}
            onDesignConceptAction={handleDesignConceptAction}
            onExportConcept={exportDesignConceptBundle}
            onPrevious={() => setActivePageId('clarity-hub')}
            onNext={() => setActivePageId('questions-checklist')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'questions-checklist':
        return (
          <QuestionsChecklistPage
            key={`${workspaceProject?.projectId ?? 'empty-qc'}-${workspaceProject?.versionNumber ?? 1}-${workspaceResetKey}`}
            project={workspaceProject}
            jobProgress={workspaceProjectJob}
            isReanalyzingProject={isReanalyzingActive}
            refreshingSections={activeRefreshingSections}
            sectionErrors={activeSectionErrors}
            onRefreshSection={(sec) => handleRefreshSection(workspaceProject, sec)}
            onToggleChecklistItem={handleToggleChecklistItem}
            onAddChecklistItem={handleAddChecklistItem}
            onSubmitClarifications={handleSubmitClarifications}
            onPrevious={() => setActivePageId('visual-resource')}
            onNext={() => setActivePageId('project-brief')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'project-brief':
        return (
          <ProjectBriefPage
            key={`${workspaceProject?.projectId ?? 'empty-brief'}-${workspaceResetKey}`}
            project={workspaceProject}
            jobProgress={workspaceProjectJob}
            isReanalyzingProject={isReanalyzingActive}
            reanalyzeError={reanalyzeErrorActive}
            onReanalyzeProject={() => handleReanalyzeProject(workspaceProject)}
            refreshingSections={activeRefreshingSections}
            sectionErrors={activeSectionErrors}
            onRefreshSection={(sec) => handleRefreshSection(workspaceProject, sec)}
            onSaveBrief={handleSaveBrief}
            onPrevious={() => setActivePageId('questions-checklist')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'history':
        return (
          <HistoryPage
            projects={projects}
            isLoading={isLoadingProjects}
            onAddNewRequest={() => startFreshRequest('dashboard')}
            onOpenInWorkspace={handleOpenInWorkspace}
            onFetchProjectHistory={fetchProjectVersionHistory}
            onFetchReportVersion={fetchProjectReportVersion}
          />
        )
      case 'settings':
        return (
          <SettingsPage
            key={user.userId}
            user={user}
            onUpdateUser={handleUpdateUser}
            projects={projects}
            onRefreshProjects={async () => {
              if (!user?.userId) return
              const refreshed = await fetchUserProjects(user.userId)
              setProjects(refreshed)
              setWorkspaceState((prev) => reconcileLoadedProjects(prev, refreshed))
            }}
            onLogOut={handleLogOut}
            onNotify={showNotification}
          />
        )
      default:
        return (
          <DashboardPage
            key={`${user.userId}-${dashboardResetKey}`}
            user={user}
            onSubmitRequest={handleSubmitRequest}
          />
        )
    }
  }

  return (
    <>
      <AppLayout
        navItems={NAV_ITEMS}
        activeItemId={activePageId}
        onSelectItem={handleSelectNavItem}
        onNavigateHome={() => setActivePageId(PUBLIC_PAGES.HOME)}
        onOpenProfile={() => setIsProfileModalOpen(true)}
        onLogOut={handleLogOut}
        user={user}
      >
        {notification && (
          <div
            role="status"
            className={`mb-4 rounded-xl border px-4 py-2.5 text-xs font-medium ${
              notification.type === 'error'
                ? 'border-burgundy-border bg-burgundy-soft text-burgundy'
                : 'border-line-strong bg-offwhite text-ink'
            }`}
          >
            {notification.message}
          </div>
        )}
        {workspaceProjectJob &&
          (workspaceProjectJob.status === 'queued' ||
            workspaceProjectJob.status === 'running') && (
            <div
              role="status"
              className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line-strong bg-offwhite px-4 py-2.5 text-xs text-ink"
            >
              <span className="font-medium">
                {workspaceProjectJob.stage ||
                  'Generating remaining analysis pages in background...'}
              </span>
              <span className="text-ink-muted">
                {workspaceProjectJob.jobType === 'show_more_designs'
                  ? workspaceProjectJob.imageProgress
                    ? `Images ${workspaceProjectJob.imageProgress.completed}/${workspaceProjectJob.imageProgress.total}`
                    : 'Generating specs...'
                  : `${(workspaceProjectJob.readyStages || []).length}/5 text stages ready${
                      workspaceProjectJob.imageProgress
                        ? ` · Images ${workspaceProjectJob.imageProgress.completed}/${workspaceProjectJob.imageProgress.total}`
                        : ''
                    }`}
              </span>
            </div>
          )}
        <ErrorBoundary
          resetKey={`${activePageId}:${activeRequestId || openedHistoryProjectId || ''}`}
          onNavigateDashboard={() => setActivePageId('dashboard')}
        >
          {renderWorkspacePage()}
        </ErrorBoundary>
      </AppLayout>

      {isProfileModalOpen && (
        <ProfileModal
          user={user}
          onSave={handleUpdateUser}
          onClose={() => setIsProfileModalOpen(false)}
        />
      )}
    </>
  )
}

function App() {
  return (
    <ThemeProvider>
      <ErrorBoundary>
        <ClarivioShell />
      </ErrorBoundary>
    </ThemeProvider>
  )
}

export default App
