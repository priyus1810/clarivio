import { useEffect, useState } from 'react'
import { LoadingState } from './components/brand/LoadingState'
import { AppLayout } from './components/layout/AppLayout'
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
  createProjectRequest,
  fetchUserProjects,
  getActiveSession,
  loginWithBackend,
  logoutSession,
  saveProjectBriefUpdates,
  signUpWithBackend,
  startGuestSession,
  toggleProjectChecklistItem,
  updateUserProfile,
} from './services/clarivioService'

function ClarivioShell() {
  const { setTheme } = useTheme()
  const [user, setUser] = useState(() => getActiveSession())
  const [activePageId, setActivePageId] = useState(() =>
    getActiveSession() ? 'dashboard' : PUBLIC_PAGES.HOME
  )
  const [authMode, setAuthMode] = useState('login')
  const [isProfileModalOpen, setIsProfileModalOpen] = useState(false)
  const [projects, setProjects] = useState([])
  const [activeProjectId, setActiveProjectId] = useState(null)
  const [isLoadingProjects, setIsLoadingProjects] = useState(false)
  const [notification, setNotification] = useState(null)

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
        setActiveProjectId(null)
        return
      }
      setIsLoadingProjects(true)
      try {
        const list = await fetchUserProjects(user.userId)
        if (!ignore) {
          setProjects(list)
          setActiveProjectId((prev) =>
            prev && list.some((p) => p.projectId === prev)
              ? prev
              : list[0]?.projectId ?? null
          )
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
  }, [user?.userId])

  const activeProject =
    projects.find((item) => item.projectId === activeProjectId) ?? null

  const applyAuthenticatedUser = (nextUser) => {
    setUser(nextUser)
    if (nextUser.themePreference === 'light' || nextUser.themePreference === 'dark') {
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
    await logoutSession()
    setUser(null)
    setProjects([])
    setActiveProjectId(null)
    setActivePageId(PUBLIC_PAGES.HOME)
  }

  const handleSubmitRequest = async ({ originalClientMessage, attachments }) => {
    const created = await createProjectRequest({
      userId: user?.userId,
      originalClientMessage,
      attachments,
    })
    setProjects((prev) => [created, ...prev])
    setActiveProjectId(created.projectId)
    setActivePageId('new-request')
    showNotification('success', 'Client request saved.')
  }

  const handleToggleChecklistItem = async (projectId, itemId) => {
    try {
      const updated = await toggleProjectChecklistItem(
        user?.userId,
        projectId,
        itemId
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
    return <HomePage onNavigateAuth={handleNavigateAuth} />
  }

  const renderWorkspacePage = () => {
    if (isLoadingProjects && activePageId !== 'history' && activePageId !== 'settings') {
      return <LoadingState message="Loading workspace..." />
    }
    switch (activePageId) {
      case 'dashboard':
        return (
          <DashboardPage
            user={user}
            onSubmitRequest={handleSubmitRequest}
          />
        )
      case 'new-request':
        return (
          <NewRequestPage
            project={activeProject}
            onPrevious={() => setActivePageId('dashboard')}
            onNext={() => setActivePageId('clarity-hub')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'clarity-hub':
        return (
          <ClarityHubPage
            project={activeProject}
            onPrevious={() => setActivePageId('new-request')}
            onNext={() => setActivePageId('visual-resource')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'visual-resource':
        return (
          <VisualResourcePage
            project={activeProject}
            onPrevious={() => setActivePageId('clarity-hub')}
            onNext={() => setActivePageId('questions-checklist')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'questions-checklist':
        return (
          <QuestionsChecklistPage
            project={activeProject}
            onToggleChecklistItem={handleToggleChecklistItem}
            onPrevious={() => setActivePageId('visual-resource')}
            onNext={() => setActivePageId('project-brief')}
            onGoToDashboard={() => setActivePageId('dashboard')}
          />
        )
      case 'project-brief':
        return (
          <ProjectBriefPage
            key={activeProject?.projectId ?? 'empty-brief'}
            project={activeProject}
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
            onAddNewRequest={() => setActivePageId('dashboard')}
          />
        )
      case 'settings':
        return (
          <SettingsPage
            key={user.userId}
            user={user}
            onUpdateUser={handleUpdateUser}
          />
        )
      default:
        return (
          <DashboardPage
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
        onSelectItem={setActivePageId}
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
        {renderWorkspacePage()}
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
      <ClarivioShell />
    </ThemeProvider>
  )
}

export default App
