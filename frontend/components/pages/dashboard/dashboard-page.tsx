"use client"

import { useSession } from '@/hooks/useSession'
import { useRouter } from 'next/navigation'
import { useEffect } from 'react'

export default function DashboardPage() {
  const { isLoading } = useSession({ requireAuth: true })
  const router = useRouter()

  useEffect(() => {
    if (isLoading) return
    router.replace('/projects')
  }, [isLoading, router])

  if (isLoading) {
    return null
  }

  return null
}
