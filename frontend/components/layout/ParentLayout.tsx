'use client'

import React, { useState, useEffect } from 'react'
import { useAppSelector } from '@/store/hooks'
import { usePathname, useRouter } from 'next/navigation'
import { AppSidebar } from "@/components/app-sidebar"
import { AppHeader } from "@/components/app-header"
import { useSidebarState } from '@/hooks/use-sidebar-state'

interface ParentLayoutProps {
  children: React.ReactNode
  title?: string
}

const ParentLayout: React.FC<ParentLayoutProps> = ({ children, title }) => {
  const { sidebarOpen, toggleSidebar } = useSidebarState()
  const { isAuthenticated, user } = useAppSelector((state) => state.auth)
  const pathname = usePathname()
  const router = useRouter()

  // Check if we're on specific pages
  const isProjectsPage = pathname === '/projects' || pathname.endsWith('/projects')
  const isClientsPage = pathname === '/clients' || pathname.endsWith('/clients')
  const isUsersPage = pathname === '/users' || pathname.endsWith('/users')
  const isClientUsersPage = pathname === '/client-users' || pathname.endsWith('/client-users')
  const isJobsQueuePage = pathname === '/jobs-queue' || pathname.endsWith('/jobs-queue')
  const isAccessTokenPage = pathname === '/access-token' || pathname.endsWith('/access-token')
  const isQualityPage = pathname === '/quality' || pathname.endsWith('/quality')
  const isQualityNewOrEditPage = pathname === '/quality/new' || /^\/quality\/\d+(\/copy)?$/.test(pathname)
  const isAdministrationPage = pathname === '/administration' || pathname.endsWith('/administration')

  // Check if we're on a project detail page (e.g., /projects/123)
  const projectDetailMatch = pathname.match(/^\/projects\/(\d+)$/)
  const isProjectDetailPage = !!projectDetailMatch
  const projectId = projectDetailMatch ? projectDetailMatch[1] : null
  const isCreateJobPage = /^\/projects\/\d+\/create-job$/.test(pathname)

  // Check if we're on a client detail page (e.g., /clients/123)
  const clientDetailMatch = pathname.match(/^\/clients\/(\d+)$/)
  const isClientDetailPage = !!clientDetailMatch

  // Check if we're on a job detail page (e.g., /jobs/123)
  const jobDetailMatch = pathname.match(/^\/jobs\/(\d+)$/)
  const isJobDetailPage = !!jobDetailMatch

  const [editProjectHandler, setEditProjectHandler] = useState<(() => void) | null>(null)
  const [editClientHandler, setEditClientHandler] = useState<(() => void) | null>(null)
  const [createClientUserHandler, setCreateClientUserHandler] = useState<(() => void) | null>(null)

  useEffect(() => {
    if (isProjectDetailPage) {
      const handleEditProject = () => {
        const event = new CustomEvent('editProjectClick')
        window.dispatchEvent(event)
      }
      setEditProjectHandler(() => handleEditProject)

      // Listen for handler updates from the page
      const updateHandler = ((e: CustomEvent) => {
        if (e.detail?.handler) {
          setEditProjectHandler(() => e.detail.handler)
        }
      }) as EventListener

      window.addEventListener('updateEditProjectHandler', updateHandler)
      return () => {
        window.removeEventListener('updateEditProjectHandler', updateHandler)
      }
    } else {
      setEditProjectHandler(null)
    }
  }, [isProjectDetailPage])

  useEffect(() => {
    if (isClientDetailPage) {
      const handleEditClient = () => {
        const event = new CustomEvent('editClientClick')
        window.dispatchEvent(event)
      }
      setEditClientHandler(() => handleEditClient)

      const handleCreateClientUser = () => {
        const event = new CustomEvent('createClientUserClick')
        window.dispatchEvent(event)
      }
      setCreateClientUserHandler(() => handleCreateClientUser)

      // Listen for handler updates from the page
      const updateEditHandler = ((e: CustomEvent) => {
        if (e.detail?.handler) {
          setEditClientHandler(() => e.detail.handler)
        }
      }) as EventListener

      const updateCreateUserHandler = ((e: CustomEvent) => {
        if (e.detail?.handler) {
          setCreateClientUserHandler(() => e.detail.handler)
        }
      }) as EventListener

      window.addEventListener('updateEditClientHandler', updateEditHandler)
      window.addEventListener('updateCreateClientUserHandler', updateCreateUserHandler)
      return () => {
        window.removeEventListener('updateEditClientHandler', updateEditHandler)
        window.removeEventListener('updateCreateClientUserHandler', updateCreateUserHandler)
      }
    } else {
      setEditClientHandler(null)
      setCreateClientUserHandler(null)
    }
  }, [isClientDetailPage])



  const sidebarWidthClass = sidebarOpen ? 'w-[220px]' : 'w-[56px]'
  const contentOffsetClass = sidebarOpen ? 'ml-[220px]' : 'ml-[56px]'

  // If user is not authenticated, render children without sidebar/header
  if (!isAuthenticated) {
    return (
      <div className="h-screen bg-gray-50">
        {children}
      </div>
    )
  }

  // If user is translator, render without sidebar and header
  if (user?.role === 'translator') {
    return (
      <div className="h-screen bg-gray-50">
        {children}
      </div>
    )
  }

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <div
        className={`fixed left-0 top-0 h-screen z-40 transition-all duration-300 ease-in-out ${sidebarWidthClass}`}
      >
        <AppSidebar isCollapsed={!sidebarOpen} onToggleSidebar={toggleSidebar} />
      </div>

      {/* Main content area */}
      <div className={`flex flex-col flex-1 transition-all duration-300 ease-in-out ${contentOffsetClass}`}>
        {/* Header */}
        {!isCreateJobPage && (
          <AppHeader
            onToggleSidebar={toggleSidebar}
            title={isProjectsPage || isClientsPage || isProjectDetailPage || isClientDetailPage || isJobsQueuePage || isQualityPage || isQualityNewOrEditPage ? '' : title}
            sidebarOpen={sidebarOpen}
            showNewProjectButton={false}
            onNewProjectClick={() => {
              // This will be handled by the projects page component
              const event = new CustomEvent('newProjectClick')
              window.dispatchEvent(event)
            }}
            showNewClientButton={isClientsPage ? false : undefined}
            onNewClientClick={() => {
              // This will be handled by the clients page component
              const event = new CustomEvent('newClientClick')
              window.dispatchEvent(event)
            }}
            showNewUserButton={isClientUsersPage || isUsersPage}
            onNewUserClick={() => {
              // This will be handled by the users page component
              const event = new CustomEvent('newUserClick')
              window.dispatchEvent(event)
            }}
            showNewAccessTokenButton={isAccessTokenPage}
            onNewAccessTokenClick={() => {
              // This will be handled by the access token page component
              const event = new CustomEvent('newAccessTokenClick')
              window.dispatchEvent(event)
            }}
            showEditProjectButton={false}
            onEditProjectClick={editProjectHandler || undefined}
            showCreateJobButton={false}
            projectId={projectId || undefined}
            showEditClientButton={false}
            onEditClientClick={editClientHandler || undefined}
            showCreateClientUserButton={false}
            onCreateClientUserClick={createClientUserHandler || undefined}
            showCreateProviderButton={isAdministrationPage && user?.role !== 'client'}
            onCreateProviderClick={() => {
              // This will be handled by the administration page component
              const event = new CustomEvent('createProviderClick')
              window.dispatchEvent(event)
            }}
            showBackButton={isJobDetailPage}
            onBack={isJobDetailPage ? () => {
              router.back()
            } : undefined}
          />
        )}

        {/* Page content */}
        {children}
      </div>
    </div>
  )
}

export default ParentLayout
