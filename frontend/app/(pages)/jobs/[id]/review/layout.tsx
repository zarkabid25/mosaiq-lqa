'use client'

import { usePathname, useRouter } from 'next/navigation'
import { useEffect } from 'react'
import { CustomToaster } from "@/components/CustomToaster"
import { useAppSelector } from '@/store/hooks'

export default function ReviewLayout({
  children,
}: {
  children: React.ReactNode
}) {
  const pathname = usePathname()
  const router = useRouter()
  const { isAuthenticated, token } = useAppSelector((state) => state.auth)
  
  // Handle authentication for review page
  useEffect(() => {
    if (!isAuthenticated || !token) {
      router.replace('/login')
      return
    }
  }, [isAuthenticated, token, router])
  
  // Show nothing while authentication is being checked
  if (!isAuthenticated || !token) {
    return null
  }

  return (
    <>
      <CustomToaster />
      <div className="h-screen w-screen overflow-hidden">
        {children}
      </div>
    </>
  )
} 