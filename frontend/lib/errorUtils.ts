// Utility for handling API errors consistently across the app

export interface ApiError {
  message: string
  status: number
  payload: any
  type: 'API_ERROR' | 'NETWORK_ERROR'
}

export function getErrorMessage(error: any): string {
  // Handle our custom API errors
  if (error && typeof error === 'object') {
    if (error.type === 'NETWORK_ERROR') {
      return error.message || 'Unable to connect to server. Please check your internet connection.'
    }
    
    if (error.type === 'API_ERROR') {
      return error.message || 'An error occurred while processing your request.'
    }
    
    // Handle other error formats
    if (error.message) {
      return error.message
    }
  }
  
  // Fallback for unknown error types
  return 'An unexpected error occurred. Please try again.'
}

export function isNetworkError(error: any): boolean {
  return error && error.type === 'NETWORK_ERROR'
}

export function isApiError(error: any): boolean {
  return error && error.type === 'API_ERROR'
}

export function getRetryMessage(error: any): string {
  if (isNetworkError(error)) {
    return 'Please check your internet connection and try again.'
  }
  
  if (isApiError(error)) {
    // Handle specific HTTP status codes
    switch (error.status) {
      case 401:
        return 'Please check your credentials and try again.'
      case 403:
        return 'You do not have permission to perform this action.'
      case 404:
        return 'The requested resource was not found.'
      case 429:
        return 'Too many requests. Please wait a moment and try again.'
      case 500:
      case 502:
      case 503:
      case 504:
        return 'Server error. Please try again in a few moments.'
      default:
        return 'Please try again.'
    }
  }
  
  return 'Please try again.'
}

export function getUserFriendlyMessage(error: any): string {
  const message = getErrorMessage(error)
  
  // Convert technical messages to user-friendly ones
  if (message.toLowerCase().includes('no active account found')) {
    return 'Invalid email or password. Please check your credentials and try again.'
  }
  
  if (message.toLowerCase().includes('invalid credentials')) {
    return 'Invalid email or password. Please try again.'
  }
  
  if (message.toLowerCase().includes('account is disabled')) {
    return 'Your account has been disabled. Please contact support.'
  }
  
  if (message.toLowerCase().includes('token')) {
    return 'Your session has expired. Please sign in again.'
  }
  
  return message
}
