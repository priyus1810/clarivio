/**
 * Pure workspace state helpers separating active request workflow state
 * from saved History projects so refreshes and History views never pollute
 * Dashboard or fresh New Request intake state.
 */

export function createInitialWorkspaceState() {
  return {
    activeRequestId: null,
    openedHistoryProjectId: null,
    workspaceResetKey: 0,
    dashboardResetKey: 0,
  }
}

export function reconcileLoadedProjects(state, loadedProjects = []) {
  const validIds = new Set(
    (Array.isArray(loadedProjects) ? loadedProjects : [])
      .map((p) => p?.projectId)
      .filter(Boolean)
  )
  return {
    ...state,
    // Never auto-select list[0] from database History on startup or refresh
    activeRequestId:
      state.activeRequestId && validIds.has(state.activeRequestId)
        ? state.activeRequestId
        : null,
    openedHistoryProjectId:
      state.openedHistoryProjectId && validIds.has(state.openedHistoryProjectId)
        ? state.openedHistoryProjectId
        : null,
  }
}

export function startFreshWorkspaceState(state) {
  return {
    activeRequestId: null,
    openedHistoryProjectId: null,
    workspaceResetKey: (state?.workspaceResetKey || 0) + 1,
    dashboardResetKey: (state?.dashboardResetKey || 0) + 1,
  }
}

export function activateSubmittedRequestState(state, projectId) {
  return {
    ...state,
    activeRequestId: projectId || null,
    openedHistoryProjectId: null,
    dashboardResetKey: (state?.dashboardResetKey || 0) + 1,
  }
}

export function openHistoryProjectState(state, projectId) {
  return {
    ...state,
    openedHistoryProjectId: projectId || null,
  }
}

export function resolveWorkspaceViews(projects = [], state = createInitialWorkspaceState()) {
  const list = Array.isArray(projects) ? projects : []
  const activeRequestProject = state.activeRequestId
    ? list.find((item) => item?.projectId === state.activeRequestId) ?? null
    : null
  const openedHistoryProject = state.openedHistoryProjectId
    ? list.find((item) => item?.projectId === state.openedHistoryProjectId) ?? null
    : null
  const workspaceProject = openedHistoryProject ?? activeRequestProject
  return {
    activeRequestProject,
    openedHistoryProject,
    newRequestProject: workspaceProject,
    workspaceProject,
  }
}

