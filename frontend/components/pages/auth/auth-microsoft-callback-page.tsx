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
} from '@/lib/auth/login-guards'
import {
  clearStoredMicrosoftState,
  getStoredMicrosoftState,
} from '@/lib/auth/microsoft'

const REDIRECT_PATH =
  process.env.NEXT_PUBLIC_MS_REDIRECT_PATH || '/auth/callback'

export default function MicrosoftCallbackPage() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const dispatch = useAppDispatch()

  const [message, setMessage] = useState('Signing you in with Microsoft...')

  useEffect(() => {
    const code = searchParams.get('code')
    const state = searchParams.get('state')
    const errorParam = searchParams.get('error')
    const errorDescription = searchParams.get('error_description')

    if (errorParam) {
      toast.error(errorDescription || 'Microsoft login was cancelled')
      router.replace('/login')
      return
    }

    if (!code) {
      toast.error('Missing authorization code from Microsoft')
      router.replace('/login')
      return
    }

    const storedState = getStoredMicrosoftState()
    if (storedState && state && storedState !== state) {
      toast.error('Invalid Microsoft login state. Please try again.')
      clearStoredMicrosoftState()
      router.replace('/login')
      return
    }

    clearStoredMicrosoftState()

    const handleCallback = async () => {
      try {
        const redirectUri = `${window.location.origin}${REDIRECT_PATH}`
        const response = await loginWithMicrosoft(code, redirectUri, state || undefined)

        const accessToken =
          response?.access ||
          response?.token ||
          response?.tokens?.access
        const refreshToken =
          response?.refresh ||
          response?.refresh_token ||
          response?.tokens?.refresh

        if (!accessToken || !refreshToken) {
          throw new Error('Missing tokens in Microsoft callback response')
        }

        const userData =
          response?.user ||
          (await fetchUserInfo(accessToken))

        if (isBlockedLoginRole(userData?.role)) {
          toast.error(LINGUIST_LOGIN_ERROR_MESSAGE)
          router.replace('/login')
          return
        }

        dispatch(
          loginSuccess({
            token: accessToken,
            user: userData,
            refreshToken,
          })
        )

        try {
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

        toast.success('Signed in with Microsoft')

        router.replace('/projects')
      } catch (error: any) {
        console.error('Microsoft login callback failed', error)
        setMessage(
          error?.message || 'Unable to complete Microsoft sign-in right now.'
        )
        toast.error(
          error?.message || 'Unable to complete Microsoft sign-in right now.'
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
            Finalizing Microsoft Login
          </h1>
          <p className="text-sm text-gray-600">{message}</p>
        </div>
      </div>
    </div>
  )
}
