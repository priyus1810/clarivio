import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createProjectRequest,
  fetchUserProjects,
  getActiveSession,
  logoutSession,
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
