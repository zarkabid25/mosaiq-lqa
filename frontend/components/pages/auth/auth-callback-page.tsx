'use client'

import { useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { toast } from '@/lib/toast'
import { useAppDispatch } from '@/store/hooks'
import { loginSuccess } from '@/store/features/auth/authSlice'
import { fetchUserInfo, loginWithMicrosoft } from '@/services/authService'
import { getPublicUsers } from '@/services/userService'
import {
  isBlockedLoginRole,
  LINGUIST_LOGIN_ERROR_MESSAGE,
  normalizeUserRole,
} from '@/lib/auth/login-guards'
import {
  clearStoredMicrosoftState,
  getStoredMicrosoftState,
} from '@/lib/auth/microsoft'

export default function AuthCallbackPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const dispatch = useAppDispatch()

  const [message, setMessage] = useState('Signing you in...')

  useEffect(() => {
    const code = searchParams.get('code')
    const state = searchParams.get('state')
    const errorParam = searchParams.get('error')
    const errorDescription = searchParams.get('error_description')

    if (errorParam) {
      toast.error(errorDescription || 'Login was cancelled')
      router.replace('/login')
      return
    }

    if (!code) {
      toast.error('Missing authorization code')
      router.replace('/login')
      return
    }

    const storedState = getStoredMicrosoftState()
    if (storedState && state && storedState !== state) {
      toast.error('Invalid login state. Please try again.')
      clearStoredMicrosoftState()
      router.replace('/login')
      return
    }

    clearStoredMicrosoftState()

    const handleCallback = async () => {
      try {
        setMessage('Authenticating with Microsoft...')
        
        const response = await loginWithMicrosoft(code)
        console.log('Microsoft login response:', response)

        const responseData = response?.data || response

        const tokenObj = responseData?.token as any
        const responseTokenObj = response?.data?.token as any

        const accessToken =
          tokenObj?.access ||
          responseTokenObj?.access ||
          responseData?.access ||
          responseData?.access_token ||
          responseData?.tokens?.access ||
          response?.access ||
          (typeof response?.token === 'string' ? response.token : null) ||
          response?.tokens?.access

        const refreshToken =
          tokenObj?.refresh ||
          responseTokenObj?.refresh ||
          responseData?.refresh ||
          responseData?.refresh_token ||
          responseData?.tokens?.refresh ||
          response?.refresh ||
          response?.refresh_token ||
          response?.tokens?.refresh

        console.log('Extracted tokens:', { accessToken: !!accessToken, refreshToken: !!refreshToken })

        if (!accessToken || !refreshToken) {
          console.error('Full response structure:', JSON.stringify(response, null, 2))
          throw new Error('Missing tokens in response. Please check the API response structure.')
        }

        setMessage('Preparing your account...')
        
        const user = responseData?.user || response?.data?.user || await fetchUserInfo(accessToken)
        if (isBlockedLoginRole(user.role)) {
          toast.error(LINGUIST_LOGIN_ERROR_MESSAGE)
          router.replace('/login')
          return
        }

        const userData = {
          id: user.id,
          email: user.email,
          first_name: user.first_name,
          last_name: user.last_name,
          display_name: user.display_name,
          role: normalizeUserRole(user.role),
          date_joined: user.date_joined,
          is_staff: user.is_staff,
          client_id: user.client_id
        }

        try {
          localStorage.setItem('token', accessToken)
          localStorage.setItem('refresh_token', refreshToken)
          localStorage.setItem('user_data', JSON.stringify(userData))
        } catch (storageError) {
          console.warn('Failed to persist auth data locally', storageError)
        }

        dispatch(
          loginSuccess({
            token: accessToken,
            user: userData,
            refreshToken,
          })
        )

        try {
          setMessage('Loading your data...')
          const publicUsers = await getPublicUsers(accessToken)
          if (publicUsers?.success && publicUsers?.data) {
            localStorage.setItem(
              'public_users_data',
              JSON.stringify(publicUsers.data)
            )
          }
        } catch (error) {
          console.warn('Failed to fetch public users after Microsoft login', error)
        }

        toast.success('Signed in successfully')
        
        setTimeout(() => {
          window.location.href = '/projects'
        }, 1000)
      } catch (error: any) {
        console.error('Login callback failed', error)
        setMessage(
          error?.message || 'Unable to complete sign-in right now.'
        )
        toast.error(
          error?.message || 'Unable to complete sign-in right now.'
        )
        setTimeout(() => router.replace('/login'), 2000)
      }
    }

    handleCallback()
  }, [dispatch, router, searchParams])

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50 px-4">
      <div className="bg-white border border-gray-200 rounded-2xl shadow-lg p-8 max-w-md w-full text-center space-y-4">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-4 border-green-500 border-t-transparent rounded-full animate-spin" />
          <h1 className="text-xl font-semibold text-gray-900">
            Signing you in
          </h1>
          <p className="text-sm text-gray-600">{message}</p>
        </div>
      </div>
    </div>
  )
}
