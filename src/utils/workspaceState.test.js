import test from 'node:test'
import assert from 'node:assert/strict'
import {
  activateSubmittedRequestState,
  createInitialWorkspaceState,
  openHistoryProjectState,
  reconcileLoadedProjects,
  resolveWorkspaceViews,
  startFreshWorkspaceState,
} from './workspaceState.js'

const SAVED_ECOMMERCE = {
  projectId: 'proj_ecommerce_1',
  projectTitle: 'E-Commerce Storefront',
  originalClientMessage: 'Build an online store with cart and checkout.',
}

const NEW_CAFE = {
  projectId: 'proj_cafe_2',
  projectTitle: 'Artisan Cafe Website',
  originalClientMessage: 'Need a cafe site with menu and table reservation.',
}

test('initial load and page refresh do not restore saved History into New Request', () => {
  const initial = createInitialWorkspaceState()
  const afterLoad = reconcileLoadedProjects(initial, [SAVED_ECOMMERCE])
  const views = resolveWorkspaceViews([SAVED_ECOMMERCE], afterLoad)

  assert.equal(afterLoad.activeRequestId, null)
  assert.equal(afterLoad.openedHistoryProjectId, null)
  assert.equal(views.newRequestProject, null)
  assert.equal(views.workspaceProject, null)
})

test('submitting a request populates New Request and clicking New Request clears active workspace without deleting History', () => {
  const savedHistory = [NEW_CAFE, SAVED_ECOMMERCE]
  let state = createInitialWorkspaceState()

  state = activateSubmittedRequestState(state, NEW_CAFE.projectId)
  let views = resolveWorkspaceViews(savedHistory, state)
  assert.equal(views.newRequestProject?.projectId, NEW_CAFE.projectId)
  assert.equal(views.workspaceProject?.projectId, NEW_CAFE.projectId)

  const prevResetKey = state.workspaceResetKey
  const prevDashKey = state.dashboardResetKey
  state = startFreshWorkspaceState(state)
  views = resolveWorkspaceViews(savedHistory, state)

  assert.equal(views.newRequestProject, null)
  assert.equal(views.workspaceProject, null)
  assert.equal(state.workspaceResetKey, prevResetKey + 1)
  assert.equal(state.dashboardResetKey, prevDashKey + 1)
  assert.equal(savedHistory.length, 2)
})

test('opening an old project from History loads it at workspace start and Sidebar New Request resets cleanly', () => {
  const savedHistory = [SAVED_ECOMMERCE]
  let state = createInitialWorkspaceState()

  state = openHistoryProjectState(state, SAVED_ECOMMERCE.projectId)
  let views = resolveWorkspaceViews(savedHistory, state)

  assert.equal(views.activeRequestProject, null)
  assert.equal(views.openedHistoryProject?.projectId, SAVED_ECOMMERCE.projectId)
  assert.equal(views.workspaceProject?.projectId, SAVED_ECOMMERCE.projectId)

  state = startFreshWorkspaceState(state)
  views = resolveWorkspaceViews(savedHistory, state)
  assert.equal(views.newRequestProject, null)
  assert.equal(views.workspaceProject, null)
  assert.equal(savedHistory.length, 1)
})

