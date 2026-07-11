'use client'

import { usePathname, useRouter } from 'next/navigation'
import { useEffect } from 'react'
import ParentLayout from '@/components/layout/ParentLayout'
import { CustomToaster } from "@/components/CustomToaster"
import { useAppSelector, useAppDispatch } from '@/store/hooks'
import { setTitle } from '@/store/features/title/titleSlice'
import { selectTitle } from '@/store/features/title/titleSelectors'

function LayoutContent({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const dispatch = useAppDispatch()
  const title = useAppSelector(selectTitle)
  const { isAuthenticated, token, user } = useAppSelector((state) => state.auth)

  // Handle authentication for all pages in this layout
  useEffect(() => {
    if (!isAuthenticated || !token) {
      router.replace('/login')
      return
    }

    // Define route-based role requirements
    const getRequiredRoles = (path: string): string[] => {
      if (path.includes('/admin')) return ['admin', 'manager']
      if (path.includes('/dashboard')) return ['admin', 'manager', 'linguist']
      // Add more role-based routes as needed
      // if (path.includes('/manager')) return ['admin', 'manager']
      return ['admin', 'manager']
    }

    const requiredRoles = getRequiredRoles(pathname)
    // if (requiredRoles.length > 0 && (!user?.role || !requiredRoles.includes(user.role))) {
    //   router.replace('/unauthorized')
    // }
  }, [isAuthenticated, token, user?.role, pathname, router])

  // Automatically update title based on route changes
  useEffect(() => {
    const getPageTitle = (path: string) => {
      if (/\/projects\/\d+\/create-job$/.test(path)) {
        return ''
      }

      // Handle dynamic routes first
      if (path.match(/\/projects\/\d+/)) {
        return 'Project Details' // Will be updated by the page component with actual name
      }

      // Handle static routes
      if (path.includes('/admin') && !path.includes('/admin/')) return 'Admin'
      if (path === '/projects' || path.endsWith('/projects')) return 'Projects'
      if (path.includes('/clients')) return 'Clients'
      if (path.includes('/connectors')) return 'Connectors'
      if (path.includes('/access-token')) return 'Access Token'
      if (path.includes('/jobs-queue')) return 'Jobs Queue'
      if (path.includes('/administration')) return 'Administration'
      if (path.includes('/jobs')) return 'Jobs'
      if (path.includes('/settings')) return 'Settings'
      if (path.includes('/profile')) return 'Profile'
      if (path.includes('/users')) return 'Users'
      if (path.includes('/quality')) return 'Quality'

      return 'Projects'
    }

    const newTitle = getPageTitle(pathname)
    dispatch(setTitle(newTitle))
  }, [pathname, dispatch]) // Automatically update when route changes

  // Show nothing while authentication is being checked
  if (!isAuthenticated || !token) {
    return null
  }

  // Linguist should NOT be wrapped with ParentLayout (no sidebar/header)
  if (String(user?.role || '').toLowerCase() === 'linguist') {
    return (
      <>
        <CustomToaster />
        {children}
      </>
    )
  }

  return (
    <>
      <CustomToaster />
      <ParentLayout title={title}>
        {children}
      </ParentLayout>
    </>
  )
}

export default function PagesLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return <LayoutContent>{children}</LayoutContent>
}
