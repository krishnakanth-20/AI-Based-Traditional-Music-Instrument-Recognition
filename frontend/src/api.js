import axios from 'axios'

const options = {
  baseURL: import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000',
  timeout: 120000,
}

export const publicApi = axios.create(options)
export const api = axios.create(options)
let session = null
let nextSessionId = 0
const listeners = new Set()

export function onSessionEnd(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function clearSession(current, message) {
  if (session !== current) return
  session = null
  listeners.forEach((listener) => listener(message))
}

function rotate(current) {
  if (!current.pending) {
    current.pending = publicApi.post('/api/auth/refresh', { refresh_token: current.refresh })
      .then(({ data }) => {
        current.access = data.access_token
        current.refresh = data.refresh_token
      })
      .catch((error) => {
        if ([400, 401, 403, 422].includes(error.response?.status)) {
          clearSession(current, 'Your session expired. Sign in again to continue.')
        }
        throw error
      })
      .finally(() => { current.pending = null })
  }
  return current.pending
}

api.interceptors.request.use((config) => {
  config.sessionIdentity ??= session?.id
  if (session && config.sessionIdentity === session.id) {
    config.sentAccess = session.access
    config.headers.set('Authorization', 'Bearer ' + session.access)
  }
  return config
})

api.interceptors.response.use(undefined, async (error) => {
  const config = error.config
  const current = session
  if (error.response?.status !== 401 || !current || config?.sessionIdentity !== current.id || config.signal?.aborted) {
    throw error
  }
  if (config.retried) {
    clearSession(current, 'Your session expired. Sign in again to continue.')
    throw error
  }
  config.retried = true
  if (config.sentAccess === current.access) await rotate(current)
  if (current !== session || config.signal?.aborted) throw error
  return api.request(config)
})

export async function signIn(credentials) {
  const { data } = await publicApi.post('/api/auth/login', credentials)
  const current = { id: ++nextSessionId, access: data.access_token, refresh: data.refresh_token, pending: null }
  session = current
  try {
    const profile = await api.get('/api/auth/me')
    if (current !== session) throw new Error('The sign-in session ended.')
    return profile.data
  } catch (error) {
    clearSession(current)
    throw error
  }
}

export async function signOut() {
  const current = session
  if (!current) return
  clearSession(current)
  try {
    await current.pending
  } finally {
    await publicApi.post('/api/auth/logout', { refresh_token: current.refresh })
  }
}

export function errorMessage(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((item) =>
    (item.loc?.at(-1)?.replaceAll('_', ' ') || 'Value') + ': ' + item.msg
  ).join('. ')
  if (error.code === 'ECONNABORTED') return 'The request timed out. Try again.'
  if (error.code === 'ERR_NETWORK') return 'The API could not be reached. Check that the backend is running.'
  return error.message || 'Something went wrong. Try again.'
}
