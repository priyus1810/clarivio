import assert from 'node:assert/strict'
import test from 'node:test'
import {
  configureClarivioAdapters,
  createProjectRequest,
  fetchUserProjects,
  getActiveSession,
  logoutSession,
  mutateCachedProjectEntry,
  removeCachedProjectEntry,
  startGuestSession,
} from './clarivioService.js'

function createStorageMock() {
  const map = new Map()
  return {
    getItem: (key) => (map.has(key) ? map.get(key) : null),
    setItem: (key, val) => map.set(key, String(val)),
    removeItem: (key) => map.delete(key),
    _map: map,
  }
}

test('closing the website clears active session and legacy localStorage session keys', async () => {
  const origWindow = globalThis.window
  const local = createStorageMock()
  const session = createStorageMock()

  // Simulate a previous user session left in localStorage from an older visit
  local.setItem(
    'clarivio_active_session',
    JSON.stringify({ userId: 'usr_prev', username: 'PreviousUser' })
  )
  local.setItem('clarivio_session_token', 'stale-token')

  globalThis.window = {
    localStorage: local,
    sessionStorage: session,
  }

  try {
    // New visitor opens website with fresh empty sessionStorage
    const restored = getActiveSession()
    assert.equal(restored, null)
    assert.equal(local.getItem('clarivio_active_session'), null)
    assert.equal(local.getItem('clarivio_session_token'), null)
  } finally {
    globalThis.window = origWindow
  }
})

test('new guest session after closing website does not inherit previous guest account or projects', async () => {
  const origWindow = globalThis.window
  const local = createStorageMock()
  const sessionA = createStorageMock()

  globalThis.window = {
    localStorage: local,
    sessionStorage: sessionA,
  }

  try {
    const guestA = await startGuestSession()
    await createProjectRequest({
      userId: guestA.userId,
      originalClientMessage: 'Guest A confidential project',
    })
    const projectsA = await fetchUserProjects(guestA.userId)
    assert.equal(projectsA.length, 1)

    // Simulate closing the website (sessionStorage wiped) and opening as Guest B
    const sessionB = createStorageMock()
    globalThis.window = {
      localStorage: local,
      sessionStorage: sessionB,
    }

    assert.equal(getActiveSession(), null)
    const guestB = await startGuestSession()
    assert.notEqual(guestB.userId, guestA.userId)
    const projectsB = await fetchUserProjects(guestB.userId)
    assert.equal(projectsB.length, 0)

    await logoutSession()
    assert.equal(getActiveSession(), null)
  } finally {
    globalThis.window = origWindow
  }
})

test('removeCachedProjectEntry and mutateCachedProjectEntry cleanly update local project cache', async () => {
  const local = createStorageMock()
  const session = createStorageMock()
  const origWindow = globalThis.window
  globalThis.window = { localStorage: local, sessionStorage: session }

  try {
    local.setItem(
      'clarivio_projects_usr_cache_1',
      JSON.stringify([
        {
          projectId: 'proj_c1',
          userId: 'usr_cache_1',
          originalClientMessage: 'Build portal',
          attachments: [{ id: 'att_1', name: 'spec.pdf', size: 120 }],
          clientRequests: [{ text: 'Build portal' }],
        },
        {
          projectId: 'proj_c2',
          userId: 'usr_cache_1',
          originalClientMessage: 'Keep me',
          attachments: [],
          clientRequests: [{ text: 'Keep me' }],
        },
      ])
    )

    const updated = mutateCachedProjectEntry('usr_cache_1', 'proj_c1', (proj) => ({
      ...proj,
      attachments: [],
      clientRequests: [],
    }))
    assert.equal(updated.attachments.length, 0)
    assert.equal(updated.clientRequests.length, 0)

    const remaining = removeCachedProjectEntry('usr_cache_1', 'proj_c1')
    assert.equal(remaining.length, 1)
    assert.equal(remaining[0].projectId, 'proj_c2')
  } finally {
    globalThis.window = origWindow
  }
})

test('registered user History persists across logout -> login even when remote backend returns empty list', async () => {
  const local = createStorageMock()
  const session = createStorageMock()
  const origWindow = globalThis.window
  globalThis.window = { localStorage: local, sessionStorage: session }
  configureClarivioAdapters({
    auth: {
      logout: async () => ({ status: 'ok' }),
    },
    projects: {
      list: async () => [],
    },
  })

  try {
    const uid = 'usr_persist_hist'
    local.setItem(
      `clarivio_projects_${uid}`,
      JSON.stringify([
        {
          projectId: 'proj_saved_1',
          userId: uid,
          projectTitle: 'Handmade Jewellery Storefront',
          originalClientMessage: 'Build an online store for handmade jewellery.',
          versionNumber: 2,
          updatedAt: '2026-12-18T05:00:00.000Z',
          projectBrief: { projectOverview: { projectDescription: 'Complete brief.' } },
        },
        {
          projectId: 'proj_deleted_1',
          userId: uid,
          projectTitle: 'Deleted Item',
          originalClientMessage: 'Delete me.',
          versionNumber: 1,
          updatedAt: '2026-12-18T04:00:00.000Z',
        },
      ])
    )
    removeCachedProjectEntry(uid, 'proj_deleted_1')

    await logoutSession()
    const reloaded = await fetchUserProjects(uid)
    assert.equal(reloaded.length, 1)
    assert.equal(reloaded[0].projectId, 'proj_saved_1')
    assert.equal(reloaded[0].projectTitle, 'Handmade Jewellery Storefront')
  } finally {
    configureClarivioAdapters({ auth: null, projects: null })
    globalThis.window = origWindow
  }
})
