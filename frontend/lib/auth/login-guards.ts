export const LINGUIST_LOGIN_ERROR_MESSAGE = "User with role linguist can't login."

export function normalizeUserRole(role?: string | null) {
  if (!role) return ''

  const normalized = String(role).toLowerCase()
  if (normalized === 'project_manager' || normalized === 'projectmanager') {
    return 'manager'
  }

  return normalized
}

export function isBlockedLoginRole(role?: string | null) {
  return String(role || '').toLowerCase() === 'linguist'
}
