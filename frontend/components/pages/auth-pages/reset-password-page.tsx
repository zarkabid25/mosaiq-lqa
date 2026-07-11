'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { toast } from '@/lib/toast'
import { resetPassword } from '@/services/authService'
import AppLogo from '@/components/app-logo'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

export default function ResetPasswordPage() {
  const router = useRouter()
  const params = useSearchParams()
  const token = params.get('token') || ''
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token) return toast.error('Invalid or missing token')
    if (password.length < 8) return toast.error('Password must be at least 8 characters')
    if (password !== confirm) return toast.error('Passwords do not match')
    setLoading(true)
    try {
      const response = await resetPassword({ token, password })

      if (response.success) {
        toast.success(response.message || 'Password reset successful. Please sign in.')
        setTimeout(() => {
          router.push('/login')
        }, 1500)
      } else {
        toast.error(response.message || 'Failed to reset password')
      }
    } catch (e: any) {
      toast.error(e?.message || 'Failed to reset password')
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
              Reset your password
            </h1>
            <p className="text-sm font-normal text-[#666666]">
              Set a new password to regain access to your workspace.
            </p>
          </div>

          {!token && (
            <div className="rounded-lg bg-amber-50 p-4 text-sm text-amber-600">
              Invalid or missing reset token. Please check your email and try again.
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-5">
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
                onChange={(e) => setPassword(e.target.value)}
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
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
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
                  <span>Resetting...</span>
                </>
              ) : (
                'Reset Password'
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
