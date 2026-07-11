'use client'

import Link from 'next/link'
import { useEffect, useState } from 'react'
import { toast } from '@/lib/toast'
import { ChevronLeft } from 'lucide-react'
import { forgotPassword } from '@/services/authService'
import AppLogo from '@/components/app-logo'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [sent, setSent] = useState(false)

  useEffect(() => {
    return () => {
      toast.dismiss()
    }
  }, [])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    try {
      await forgotPassword({ email })
      toast.success('You will receive an email if there is an account with this email')
      setSent(true)
    } catch (e: any) {
      console.error('Forgot password error:', e)
      toast.success('You will receive an email if there is an account with this email')
      setSent(true)
    } finally {
      setLoading(false)
    }
  }

  const handleResend = async () => {
    if (!email) return
    setLoading(true)
    try {
      await forgotPassword({ email })
      toast.success('You will receive an email if there is an account with this email')
    } catch (e: any) {
      console.error('Forgot password resend error:', e)
      toast.success('You will receive an email if there is an account with this email')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="relative flex min-h-screen flex-col bg-white">
      <nav className="flex h-[56px] w-full items-center justify-between border-b border-[#081F400F] bg-white px-5 py-3">
        <Link href="/login" aria-label="Go to login page" className="inline-flex">
          <AppLogo className="block h-[19px] w-[74px]" />
        </Link>
      </nav>

      <main className="flex flex-1 items-center justify-center p-4">
        {sent ? (
          <div className="w-full max-w-[440px] space-y-8 bg-white p-6 text-center">
            <div className="space-y-4">
              <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-slate-50">
                <svg
                  className="h-8 w-8 text-[#1FAA73]"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                  xmlns="http://www.w3.org/2000/svg"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
                  />
                </svg>
              </div>
              <div className="space-y-2">
                <h1 className="text-3xl font-bold tracking-tight text-[#0f172a]">
                  Check your email
                </h1>
                <p className="text-sm text-slate-500">
                  We&apos;ve sent a password reset link to{' '}
                  <span className="font-semibold text-[#0f172a]">{email}</span>
                </p>
              </div>
            </div>

            <div className="space-y-4">
              <button
                type="button"
                onClick={handleResend}
                disabled={loading}
                aria-busy={loading}
                className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#1FAA73] text-base font-medium text-white shadow-none transition-colors hover:bg-[#1d9f6a] disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                    <span>Sending...</span>
                  </>
                ) : (
                  'Resend email'
                )}
              </button>
              <Link
                href="/login"
                className="flex items-center justify-center gap-2 text-sm font-semibold text-slate-500 transition-colors hover:text-[#0f172a]"
              >
                <ChevronLeft className="h-4 w-4" />
                Back to Sign In
              </Link>
            </div>
          </div>
        ) : (
          <div className="w-full max-w-[440px] space-y-8 bg-white p-6">
            <div className="space-y-2 text-left">
              <h1 className="text-3xl font-bold tracking-tight text-[#0f172a]">
                Forget Password
              </h1>
              <p className="text-sm text-slate-500">
                No worries, we&apos;ll send you reset instructions.
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-6">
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
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Enter your email"
                  className="h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus:border-[#1FAA73] focus-visible:border-[#1FAA73]"
                />
              </div>

              <button
                type="submit"
                disabled={loading}
                aria-busy={loading}
                className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#1FAA73] text-base font-medium text-white shadow-none transition-colors hover:bg-[#1d9f6a] disabled:opacity-70"
              >
                {loading ? (
                  <>
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />
                    <span>Sending...</span>
                  </>
                ) : (
                  'Reset Password'
                )}
              </button>

              <Link
                href="/login"
                className="flex items-center justify-center gap-2 text-sm font-semibold text-slate-500 transition-colors hover:text-[#0f172a]"
              >
                <ChevronLeft className="h-4 w-4" />
                Back to Sign In
              </Link>
            </form>
          </div>
        )}
      </main>

      <div className="absolute bottom-5 left-1/2 -translate-x-1/2 text-center text-[10px] text-[rgba(8,31,64,0.5)]">
        © 2026 MosAIQ LQA. All rights reserved.
      </div>
    </div>
  )
}
