import { apiRequest } from './api'

export type LoginResponse = {
  access: string
  refresh: string
  user_info?: {
    email: string
    user_type?: string
    role?: string
    display_name?: string
  }
}

export type UserInfoResponse = {
  id: number
  email: string
  first_name: string | null
  last_name: string | null
  display_name: string
  role: string
  date_joined: string
  is_staff: boolean
  client_id?: number // For client role users
}


// User Login
// This endpoint returns an access token and a refresh token
export async function login(email: string, password: string, rememberMe: boolean = false): Promise<LoginResponse> {
  return apiRequest<LoginResponse>('/token/', 'POST', {
    email,
    password,
    remember_me: rememberMe,
  })
}


// Fetch User Info
// This endpoint returns the user's email and role
export async function fetchUserInfo(token: string): Promise<UserInfoResponse> {
  const response = await apiRequest('/users/me/', 'GET', undefined, token) as any
  console.log('fetchUserInfo - Raw API response:', response)
  
  // Handle different response structures
  let userData: UserInfoResponse
  if (response.data) {
    console.log('fetchUserInfo - Using response.data:', response.data)
    userData = response.data as UserInfoResponse
  } else {
    console.log('fetchUserInfo - Using direct response:', response)
    userData = response as UserInfoResponse
  }
  
  // For client role users, fetch client_id from the dedicated endpoint
  if (userData.role === 'client' && userData.id) {
    try {
      const clientResponse = await apiRequest(`/clients/by-user/${userData.id}/`, 'GET', undefined, token) as any
      console.log('fetchUserInfo - Client API response:', clientResponse)
      
      if (clientResponse.data?.id) {
        userData.client_id = clientResponse.data.id
        console.log('fetchUserInfo - Added client_id from /clients/by-user/:', userData.client_id)
      }
    } catch (error) {
      console.error('fetchUserInfo - Error fetching client_id:', error)
    }
  }
  
  return userData
}


// User Logout
export async function logout(refresh: string, token: string): Promise<void> {
  return apiRequest('/logout/', 'POST', { refresh: refresh }, token)
}

// Setup Password API
export type PasswordSetupPayload = {
  token: string
  password: string
  password_confirm: string
}

export type PasswordSetupResponse = {
  success: boolean
  message?: string
  data?: any
}

export async function setupPassword(payload: PasswordSetupPayload): Promise<PasswordSetupResponse> {
  try {
    const response = await apiRequest('/users/setup-password/', 'POST', payload) as any
    
    return {
      success: true,
      data: response,
      message: response.message || 'Password setup successfully'
    }
  } catch (error: any) {
    console.error('Error setting up password:', error)
    
    let errorMessage = 'Failed to set up password'
    if (error && typeof error === 'object') {
      if (error.message) {
        errorMessage = error.message
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || 'Unknown error'}`
      } else if (error.payload?.detail) {
        errorMessage = error.payload.detail
      }
    }
    
    return {
      success: false,
      message: errorMessage
    }
  }
}

// Forgot Password API
export type ForgotPasswordPayload = {
  email: string
}

export type ForgotPasswordResponse = {
  success: boolean
  message?: string
  data?: any
}

export async function forgotPassword(payload: ForgotPasswordPayload): Promise<ForgotPasswordResponse> {
  try {
    const response = await apiRequest('/password/forgot/', 'POST', payload) as any
    
    return {
      success: true,
      data: response,
      message: response.message || 'Password reset link sent successfully'
    }
  } catch (error: any) {
    console.error('Error sending forgot password request:', error?.message || error?.payload || error || 'Unknown error')
    
    let errorMessage = 'User with this email does not exist'
    if (error && typeof error === 'object') {
      // Prefer server-provided messages
      const payloadErr = (error as any).payload
      if (payloadErr) {
        if (typeof payloadErr === 'string') {
          errorMessage = payloadErr
        } else if (payloadErr.detail) {
          errorMessage = payloadErr.detail
        } else if (payloadErr.message) {
          errorMessage = payloadErr.message
        } else if (payloadErr.email) {
          // Field error for email (e.g., user not found)
          const emailErr = payloadErr.email
          if (Array.isArray(emailErr)) errorMessage = emailErr[0]
          else if (typeof emailErr === 'string') errorMessage = emailErr
        }
      } else if (error.message) {
        errorMessage = error.message
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || 'Unknown error'}`
      }
    }
    
    return {
      success: false,
      message: errorMessage
    }
  }
}

// Reset Password API
export type ResetPasswordPayload = {
  token: string
  password: string
}

export type ResetPasswordResponse = {
  success: boolean
  message?: string
  data?: any
}

export async function resetPassword(payload: ResetPasswordPayload): Promise<ResetPasswordResponse> {
  try {
    const response = await apiRequest('/password/reset/', 'POST', payload) as any
    
    return {
      success: true,
      data: response,
      message: response.message || 'Password reset successfully'
    }
  } catch (error: any) {
    console.error('Error resetting password:', error)
    
    let errorMessage = 'Failed to reset password'
    if (error && typeof error === 'object') {
      if (error.message) {
        errorMessage = error.message
      } else if (error.status) {
        errorMessage = `API Error ${error.status}: ${error.payload?.detail || 'Unknown error'}`
      } else if (error.payload?.detail) {
        errorMessage = error.payload.detail
      }
    }
    
    return {
      success: false,
      message: errorMessage
    }
  }
}

export interface MicrosoftLoginResponse {
  success?: boolean
  data?: {
    access?: string
    refresh?: string
    access_token?: string
    refresh_token?: string
    token?: string
    tokens?: {
      access?: string
      refresh?: string
    }
    user?: UserInfoResponse
  }
  access?: string
  refresh?: string
  access_token?: string
  refresh_token?: string
  token?: string
  user?: UserInfoResponse
  tokens?: {
    access?: string
    refresh?: string
  }
}

export async function loginWithMicrosoft(
  code: string,
  redirectUri?: string,
  state?: string
): Promise<MicrosoftLoginResponse> {
  return apiRequest('/users/microsoft/', 'POST', {
    code,
    ...(redirectUri ? { redirect_uri: redirectUri } : {}),
    ...(state ? { state } : {}),
  })
}
