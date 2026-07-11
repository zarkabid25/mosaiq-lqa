import { createSlice, PayloadAction } from '@reduxjs/toolkit'

interface AuthState {
  isAuthenticated: boolean
  token: string | null
  user: {
    id: number
    email: string
    first_name: string | null
    last_name: string | null
    display_name: string
    role: string
    date_joined: string
    is_staff: boolean
    client_id?: number
  } | null
  refreshToken: string | null
}

const initialState: AuthState = {
  isAuthenticated: false,
  token: null,
  user: null,
  refreshToken: null
}

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    loginSuccess(state, action: PayloadAction<{ 
      token: string; 
      user: {
        id: number
        email: string
        first_name: string | null
        last_name: string | null
        display_name: string
        role: string
        date_joined: string
        is_staff: boolean
        client_id?: number
      }; 
      refreshToken: string 
    }>) {
      console.log('Redux loginSuccess - Received payload:', action.payload)
      console.log('Redux loginSuccess - User data:', action.payload.user)
      
      state.token = action.payload.token
      state.user = action.payload.user
      state.isAuthenticated = true
      state.refreshToken = action.payload.refreshToken // Reset refresh token on login
      
      console.log('Redux loginSuccess - Updated state.user:', state.user)
    },
    logout(state) {
      state.token = null
      state.user = null
      state.isAuthenticated = false
      state.refreshToken = null // Reset refresh token on logout

      if (typeof window !== 'undefined') {
        try {
          localStorage.removeItem('token')
          localStorage.removeItem('refresh_token')
          localStorage.removeItem('user_data')
          localStorage.removeItem('public_users_data')
        } catch (error) {
          console.warn('Failed to clear auth data from storage:', error)
        }
      }
    },
    hydrateAuth(state) {
      const token = localStorage.getItem('token')
      const userDataString = localStorage.getItem('user_data')
      const refreshToken = localStorage.getItem('refresh_token')

      if (token && userDataString) {
        try {
          const userData = JSON.parse(userDataString)
          state.token = token
          state.user = userData
          state.isAuthenticated = true
          state.refreshToken = refreshToken
        } catch (error) {
          // If parsing fails, clear the invalid data
          localStorage.removeItem('user_data')
          localStorage.removeItem('token')
          localStorage.removeItem('refresh_token')
        }
      }
    },
  },
})

export const { loginSuccess, logout, hydrateAuth } = authSlice.actions
export default authSlice.reducer
