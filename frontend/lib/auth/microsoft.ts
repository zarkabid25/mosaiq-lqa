const SCOPE =
  process.env.NEXT_PUBLIC_MS_SCOPE || 'openid profile email offline_access'
const REDIRECT_PATH =
  process.env.NEXT_PUBLIC_MS_REDIRECT_PATH || '/auth/callback'

const STATE_STORAGE_KEY = 'ms_auth_state'
const PUBLIC_USERS_DATA_KEY = 'public_users_data'

function getMicrosoftCredentials(): { client_id: string; tenant_id: string } | null {
  if (typeof window === 'undefined') return null
  
  try {
    const storedData = localStorage.getItem(PUBLIC_USERS_DATA_KEY)
    if (!storedData) return null
    
    const data = JSON.parse(storedData)
    if (data?.client_id && data?.tenant_id) {
      return {
        client_id: data.client_id,
        tenant_id: data.tenant_id
      }
    }
  } catch (error) {
    console.warn('Failed to read Microsoft credentials from localStorage', error)
  }
  
  return null
}

export function buildMicrosoftAuthUrl(): string | null {
  if (typeof window === 'undefined') {
    return null
  }

  const credentials = getMicrosoftCredentials()
  if (!credentials || !credentials.client_id) {
    console.warn('Microsoft OAuth credentials not found. Please log in first to fetch credentials.')
    return null
  }

  const redirectUri = `${window.location.origin}${REDIRECT_PATH}`
  const state =
    typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID()
      : Math.random().toString(36).substring(2) + Date.now().toString(36)

  try {
    sessionStorage.setItem(STATE_STORAGE_KEY, state)
  } catch (error) {
    console.warn('Unable to store Microsoft auth state', error)
  }

  const params = new URLSearchParams({
    client_id: credentials.client_id,
    response_type: 'code',
    redirect_uri: redirectUri,
    response_mode: 'query',
    scope: SCOPE,
    state: state
  })

  return `https://login.microsoftonline.com/${credentials.tenant_id}/oauth2/v2.0/authorize?${params.toString()}`
}

export function getStoredMicrosoftState(): string | null {
  if (typeof window === 'undefined') return null
  try {
    return sessionStorage.getItem(STATE_STORAGE_KEY)
  } catch {
    return null
  }
}

export function clearStoredMicrosoftState(): void {
  if (typeof window === 'undefined') return
  try {
    sessionStorage.removeItem(STATE_STORAGE_KEY)
  } catch {
    /* noop */
  }
}

