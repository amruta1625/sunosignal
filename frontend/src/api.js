const SESSION = 'sunosignal.workspace'
let opening

export class ApiError extends Error {
  constructor(status, message) {
    super(message)
    this.status = status
  }
}

export async function api(path, options = {}) {
  const headers = new Headers(options.headers)
  const token = localStorage.getItem(SESSION)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  let response
  try {
    response = await fetch(`/api${path}`, { ...options, headers })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new ApiError(0, 'The server could not be reached. Check your connection and try again.')
  }
  if (!response.ok) {
    const issue = await response.json().catch(() => ({}))
    const detail = typeof issue.detail === 'string' ? issue.detail : 'Check the supplied values and try again.'
    throw new ApiError(response.status, detail)
  }
  if (response.status === 204) return
  return options.audio ? response.arrayBuffer() : response.json()
}

export function json(method, body) {
  return { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
}

export function workspace() {
  if (localStorage.getItem(SESSION)) return Promise.resolve()
  if (!opening) {
    opening = api('/workspaces', { method: 'POST' })
      .then(({ token }) => localStorage.setItem(SESSION, token))
      .finally(() => { opening = undefined })
  }
  return opening
}

export const conversationKey = 'sunosignal.conversation'

export function clearWorkspace() {
  localStorage.removeItem(SESSION)
  localStorage.removeItem(conversationKey)
}
