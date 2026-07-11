'use client'

import Link from 'next/link'
import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useAppDispatch, useAppSelector } from '@/store/hooks'
import { loginSuccess, hydrateAuth } from '@/store/features/auth/authSlice'
import { login, fetchUserInfo } from '@/services/authService'
import { getPublicUsers } from '@/services/userService'
import { toast } from '@/lib/toast'
import { getUserFriendlyMessage, isNetworkError, getRetryMessage } from '@/lib/errorUtils'
import { buildMicrosoftAuthUrl } from '@/lib/auth/microsoft'
import {
  isBlockedLoginRole,
  LINGUIST_LOGIN_ERROR_MESSAGE,
  normalizeUserRole,
} from '@/lib/auth/login-guards'
import AppLogo from '@/components/app-logo'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

export default function LoginPage() {
  const dispatch = useAppDispatch()
  const router = useRouter()
  const isAuthenticated = useAppSelector((state) => state.auth.isAuthenticated)

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [loading, setLoading] = useState(false)
  const [microsoftLoading, setMicrosoftLoading] = useState(false)
  const [rememberMe] = useState(false)

  const handleEmailChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setEmail(e.target.value)
  }

  const handlePasswordChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setPassword(e.target.value)
  }

  useEffect(() => {
    dispatch(hydrateAuth())
  }, [dispatch])

  useEffect(() => {
    const ensureMicrosoftCredentials = async () => {
      if (typeof window === 'undefined') return
      try {
        const existing = localStorage.getItem('public_users_data')
        if (existing) return

        const publicUsers = await getPublicUsers()
        if (publicUsers?.success && publicUsers?.data) {
          localStorage.setItem('public_users_data', JSON.stringify(publicUsers.data))
        }
      } catch (error) {
        console.warn('Failed to preload Microsoft credentials', error)
      }
    }

    ensureMicrosoftCredentials()
  }, [])

  const user = useAppSelector((state) => state.auth.user)
  useEffect(() => {
    if (isAuthenticated && user) {
      router.push('/projects')
    }
  }, [isAuthenticated, user, router])

  const handleMicrosoftLogin = async () => {
    try {
      setMicrosoftLoading(true)
      const authUrl = buildMicrosoftAuthUrl()
      if (!authUrl) {
        setMicrosoftLoading(false)
        toast.error('Microsoft login credentials not available. Please log in with email/password first to enable Microsoft login.')
        return
      }

      await new Promise<void>((resolve) => {
        window.requestAnimationFrame(() => resolve())
      })

      window.location.href = authUrl
    } catch (error) {
      setMicrosoftLoading(false)
      console.error('Failed to build Microsoft auth url', error)
      toast.error('Unable to start Microsoft login right now')
    }
  }

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)

    try {
      const tokens = await login(email, password, rememberMe)
      if (isBlockedLoginRole(tokens.user_info?.role)) {
        toast.error(LINGUIST_LOGIN_ERROR_MESSAGE)
        return
      }

      const user = await fetchUserInfo(tokens.access)
      if (isBlockedLoginRole(user.role)) {
        toast.error(LINGUIST_LOGIN_ERROR_MESSAGE)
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
        localStorage.setItem('token', tokens.access)
        localStorage.setItem('refresh_token', tokens.refresh)
        localStorage.setItem('user_data', JSON.stringify(userData))
      } catch (storageError) {
        console.warn('Failed to persist auth data locally', storageError)
      }

      dispatch(loginSuccess({
        token: tokens.access,
        user: userData,
        refreshToken: tokens.refresh
      }))

      try {
        const publicUsers = await getPublicUsers(tokens.access)
        if (publicUsers?.success && publicUsers?.data) {
          localStorage.setItem('public_users_data', JSON.stringify(publicUsers.data))
        }
      } catch (publicUsersError) {
        console.warn('Failed to fetch public users data', publicUsersError)
      }

      toast.success('Logged in successfully')

      setTimeout(() => {
        router.push('/projects')
      }, 1000)
    } catch (err: any) {
      const errorMessage = getUserFriendlyMessage(err)
      const retryMessage = getRetryMessage(err)

      if (isNetworkError(err)) {
        toast.error(`Unable to connect to server. ${retryMessage}`)
      } else {
        toast.error(errorMessage)
      }
    } finally {
      setLoading(false)
    }
  }

  if (isAuthenticated) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50">
        <div className="text-center">
          <div className="mx-auto mb-4 h-8 w-8 animate-spin rounded-full border-b-2 border-green-600" />
          <p className="text-gray-600">Redirecting...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="relative flex min-h-screen flex-col bg-white">
      <nav className="flex h-[56px] w-full items-center justify-between border-b border-[#081F400F] bg-white px-5 py-3">
        <Link href="/login" aria-label="Go to login page" className="inline-flex">
          <AppLogo className="block h-[19px] w-[74px]" />
        </Link>
      </nav>

      <main className="flex flex-1 items-center justify-center p-4">
        <div className="w-full max-w-[440px] space-y-6 bg-white p-6">
          <div className="space-y-2 text-left">
            <h1 className="text-2xl font-bold tracking-tight text-[#333333]">
              Sign In to MosAIQ LQA
            </h1>
            <p className="text-sm font-normal text-[#666666]">
              Your platform for Language Quality Assurance.
            </p>
          </div>

          <div className="space-y-6">
            <button
              type="button"
              onClick={handleMicrosoftLogin}
              disabled={microsoftLoading}
              className="flex h-12 w-full items-center justify-center gap-3 rounded-lg border border-[rgba(204,208,215,0.7)] bg-white font-medium text-[#333333] shadow-none transition-colors hover:bg-slate-50"
            >
              {microsoftLoading ? (
                <>
                  <div className="h-5 w-5 animate-spin rounded-full border-2 border-[#1FAA73] border-t-transparent" />
                  <span>Redirecting...</span>
                </>
              ) : (
                <>
                  <svg
                    className="h-5 w-5"
                    viewBox="0 0 23 23"
                    xmlns="http://www.w3.org/2000/svg"
                  >
                    <path fill="#f35325" d="M1 1h10v10H1z" />
                    <path fill="#81bc06" d="M12 1h10v10H12z" />
                    <path fill="#05a6f0" d="M1 12h10v10H1z" />
                    <path fill="#ffba08" d="M12 12h10v10H12z" />
                  </svg>
                  <span>Continue with Microsoft</span>
                </>
              )}
            </button>

            <div className="relative flex items-center justify-center">
              <div className="absolute inset-0 flex items-center">
                <span className="w-full border-t border-[rgba(219,222,227,0.4)]" />
              </div>
              <span className="relative bg-white px-4 text-[10px] font-medium uppercase text-[rgba(8,31,64,0.5)]">
                OR
              </span>
            </div>

            <form onSubmit={handleLogin} className="space-y-6">
              <div className="space-y-2">
                <Label htmlFor="email" className="text-sm font-semibold text-[#333333]">
                  Email
                </Label>
                <Input
                  id="email"
                  type="email"
                  required
                  disabled={loading}
                  value={email}
                  onChange={handleEmailChange}
                  placeholder="Enter your email"
                  className="h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus:border-[#1FAA73] focus-visible:border-[#1FAA73]"
                />
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Label htmlFor="password" className="text-sm font-semibold text-[#333333]">
                    Password
                  </Label>
                  <Link
                    href="/forgot-password"
                    className="text-xs font-medium text-[#1FAA73] hover:underline"
                  >
                    Forget password
                  </Link>
                </div>
                <Input
                  id="password"
                  type="password"
                  required
                  disabled={loading}
                  value={password}
                  onChange={handlePasswordChange}
                  placeholder="Enter your password"
                  className="h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus:border-[#1FAA73] focus-visible:border-[#1FAA73]"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                aria-busy={loading}
                className="flex h-12 w-full items-center justify-center gap-2 rounded-lg bg-[#1FAA73] text-base font-semibold text-white shadow-none transition-colors hover:bg-[#1d9f6a] disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                    <span>Signing in...</span>
                  </>
                ) : (
                  'Sign In'
                )}
              </button>
            </form>
          </div>
        </div>
      </main>

      <div className="absolute bottom-5 left-1/2 -translate-x-1/2 text-center text-[10px] text-[rgba(8,31,64,0.5)]">
        © 2026 MosAIQ LQA. All rights reserved.
      </div>
    </div>
  )
}
