'use client'

import Link from 'next/link'
import { useState, useEffect } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { toast } from '@/lib/toast'
import { getUserFriendlyMessage, isNetworkError, getRetryMessage } from '@/lib/errorUtils'
import { setupClientUserPassword, ClientUserPasswordSetupPayload } from '@/services/clientService'
import AppLogo from '@/components/app-logo'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

export default function ClientSetupPasswordPage() {
  const router = useRouter()
  const searchParams = useSearchParams()

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [token, setToken] = useState<string | null>(null)

  // Extract token from URL parameters
  useEffect(() => {
    const tokenParam = searchParams.get('token')
    if (tokenParam) {
      setToken(tokenParam)
    } else {
      setError('Invalid or missing invitation token')
    }
  }, [searchParams])

  // Clear error when user starts typing
  const handlePasswordChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setPassword(e.target.value)
    if (error) setError('')
  }

  const handleConfirmPasswordChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setConfirmPassword(e.target.value)
    if (error) setError('')
  }

  const handleSetupPassword = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token) {
      setError('Invalid or missing invitation token')
      return
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match')
      return
    }

    if (password.length < 8) {
      setError('Password must be at least 8 characters long')
      return
    }

    setLoading(true)
    setError('')

    try {
      const payload: ClientUserPasswordSetupPayload = {
        token: token,
        password: password,
        password_confirm: confirmPassword
      }

      const response = await setupClientUserPassword(payload)

      if (response.success) {
        toast.success('Password setup successfully', {
          description: 'Redirecting to login...',
          duration: 1500,
        })

        setTimeout(() => {
          router.push('/login')
        }, 1500)
      } else {
        setError(response.message || 'Failed to set up password')
        if (response.message) {
          toast.error(response.message)
        }
      }

    } catch (err: any) {
      const errorMessage = getUserFriendlyMessage(err)
      const retryMessage = getRetryMessage(err)

      setError(errorMessage)

      if (isNetworkError(err)) {
        toast.error(`Unable to connect to server. ${retryMessage}`)
      } else {
        toast.error(errorMessage)
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <nav className="flex h-[56px] w-full items-center justify-between border-b border-[#081F400F] bg-white px-5 py-3">
        <Link href="/login" aria-label="Go to login page" className="inline-flex">
          <AppLogo className="block h-[19px] w-[74px]" />
        </Link>
      </nav>

      <main className="flex flex-1 items-center justify-center p-4">
        <div className="w-full max-w-[440px] space-y-6 bg-white p-6">
          <div className="space-y-2 text-left">
            <h1 className="text-2xl font-bold tracking-tight text-[#333333]">
              Setup your password
            </h1>
            <p className="text-sm font-normal text-[#666666]">
              Create a secure password to access your workspace.
            </p>
          </div>

          {!token && (
            <div className="rounded-lg bg-amber-50 p-4 text-sm text-amber-600">
              Invalid or missing reset token. Please check your email and try again.
            </div>
          )}

          {error && (
            <div className="rounded-lg bg-red-50 p-4 text-sm text-red-600">
              {error}
            </div>
          )}

          <form onSubmit={handleSetupPassword} className="space-y-5">
            <div className="space-y-2">
              <Label htmlFor="password" className="text-sm font-semibold text-[#333333]">
                Password
              </Label>
              <Input
                id="password"
                type="password"
                required
                disabled={loading}
                value={password}
                onChange={handlePasswordChange}
                placeholder="Enter your password"
                minLength={8}
                className="h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus:border-[#1FAA73] focus-visible:border-[#1FAA73]"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="confirmPassword" className="text-sm font-semibold text-[#333333]">
                Confirm password
              </Label>
              <Input
                id="confirmPassword"
                type="password"
                required
                disabled={loading}
                value={confirmPassword}
                onChange={handleConfirmPasswordChange}
                placeholder="Confirm your password"
                minLength={8}
                className="h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus:border-[#1FAA73] focus-visible:border-[#1FAA73]"
              />
            </div>

            <button
              type="submit"
              disabled={!token || loading}
              aria-busy={loading}
              className="flex h-12 w-full items-center justify-center gap-2 rounded-lg bg-[#1FAA73] text-base font-semibold text-white shadow-none transition-colors hover:bg-[#1d9f6a] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {loading ? (
                <>
                  <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                  <span>Setting up...</span>
                </>
              ) : (
                'Setup Password'
              )}
            </button>
          </form>

          <div className="text-center text-[10px] leading-relaxed text-[rgba(8,31,64,0.6)]">
            By clicking continue, you agree to our{' '}
            <a href="#" className="text-[rgba(8,31,64,0.6)] underline hover:opacity-80">
              Terms of Service
            </a>{' '}
            and{' '}
            <a href="#" className="text-[rgba(8,31,64,0.6)] underline hover:opacity-80">
              Privacy Policy
            </a>
            .
          </div>
        </div>
      </main>
    </div>
  )
}
