"use client"



// import {  Bell,  Menu, User, Settings, LogOut } from "lucide-react"
import { Menu, Plus, Edit, ArrowLeft } from "lucide-react"
import Link from "next/link"
import { useAppDispatch, useAppSelector } from '@/store/hooks'
import { Button } from "@/components/ui/button"
import { logout } from '@/store/features/auth/authSlice'
import { logout as apiLogout } from '@/services/authService'
import { useRouter } from 'next/navigation'
import { toast } from '@/lib/toast'

interface AppHeaderProps {
  onToggleSidebar?: () => void
  title?: string
  showNewProjectButton?: boolean
  onNewProjectClick?: () => void
  showNewClientButton?: boolean
  onNewClientClick?: () => void
  showNewUserButton?: boolean
  onNewUserClick?: () => void
  showNewAccessTokenButton?: boolean
  onNewAccessTokenClick?: () => void
  showEditProjectButton?: boolean
  onEditProjectClick?: () => void
  showCreateJobButton?: boolean
  projectId?: string | number
  showEditClientButton?: boolean
  onEditClientClick?: () => void
  showCreateClientUserButton?: boolean
  onCreateClientUserClick?: () => void
  showCreateProviderButton?: boolean
  onCreateProviderClick?: () => void
  sidebarOpen?: boolean
  showBackButton?: boolean
  onBack?: () => void
}

export function AppHeader({
  onToggleSidebar,
  title = "Projects",
  showNewProjectButton = false,
  onNewProjectClick,
  showNewClientButton = false,
  onNewClientClick,
  showNewUserButton = false,
  onNewUserClick,
  showNewAccessTokenButton = false,
  onNewAccessTokenClick,
  showEditProjectButton = false,
  onEditProjectClick,
  showCreateJobButton = false,
  projectId,
  showEditClientButton = false,
  onEditClientClick,
  showCreateClientUserButton = false,
  onCreateClientUserClick,
  showCreateProviderButton = false,
  onCreateProviderClick,
  sidebarOpen = true,
  showBackButton = false,
  onBack
}: AppHeaderProps) {
  const router = useRouter()
  const dispatch = useAppDispatch()
  const refreshToken = useAppSelector((state) => state.auth.refreshToken)
  const accessToken = useAppSelector((state) => state.auth.token)
  const user = useAppSelector((state) => state.auth.user)

  const handleBack = () => {
    if (onBack) {
      onBack()
    } else {
      router.back()
    }
  }

  const handleLogout = async () => {
    try {
      if (accessToken && refreshToken) {
        await apiLogout(refreshToken, accessToken)
      }
    } catch (error) {
      console.warn('Logout failed or already invalidated')
    }
    dispatch(logout())
    toast.success('Logged out successfully')

    // Immediate redirect to login page
    window.location.href = '/login'
  }

  // If no title and no action buttons to show, render nothing (page has its own header)
  const hasActions = showNewProjectButton || showNewClientButton || showNewUserButton ||
    showNewAccessTokenButton || showEditProjectButton || showCreateJobButton || showEditClientButton ||
    showCreateClientUserButton || showCreateProviderButton || showBackButton

  if (!title && !hasActions) {
    return null
  }

  return (
    <header className="bg-white border-b border-gray-200 py-4 sticky top-0 z-50">
      <div className={`flex items-center justify-between w-full transition-all duration-300 ${sidebarOpen ? 'px-6' : 'px-4'
        }`}>
        <div className="flex items-center gap-4">
          {showBackButton && (
            <button
              onClick={handleBack}
              className="inline-flex items-center justify-center rounded-lg text-gray-500 hover:text-gray-900 hover:bg-gray-100 p-2 transition-all duration-200"
            >
              <ArrowLeft className="w-5 h-5" />
              <span className="sr-only">Back</span>
            </button>
          )}

          {title && (
            <div className="flex items-center min-w-0">
              <h1 className="max-w-[400px] truncate text-[15px] font-semibold text-[#081f40]">{title}</h1>
            </div>
          )}
        </div>

        {/* Action Buttons */}
        {showNewProjectButton && (
          <Button
            size="sm"
            className="gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90"
            onClick={onNewProjectClick}
          >
            <Plus className="h-4 w-4" />
            Create Project
          </Button>
        )}

        {showNewClientButton && (
          <Button
            size="sm"
            className="gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90"
            onClick={onNewClientClick}
          >
            <Plus className="h-4 w-4" />
            Create Client
          </Button>
        )}

        {showNewUserButton && (
          <Button
            size="sm"
            className="gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90"
            onClick={onNewUserClick}
          >
            <Plus className="h-4 w-4" />
            Create User
          </Button>
        )}

        {showNewAccessTokenButton && (
          <Button
            size="sm"
            className="gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90"
            onClick={onNewAccessTokenClick}
          >
            <Plus className="h-4 w-4" />
            Create Access Token
          </Button>
        )}

        {/* Project Action Buttons - Grouped together */}
        {(showEditProjectButton || showCreateJobButton) && (
          <div className="flex items-center gap-3">
            {showEditProjectButton && onEditProjectClick && (
              <Button
                variant="outline"
                size="sm"
                className="gap-2 text-gray-700 hover:text-gray-900 hover:bg-gray-50 border-gray-300 h-9 text-sm px-4 rounded-lg transition-colors duration-200 font-medium"
                onClick={onEditProjectClick}
              >
                <Edit className="h-4 w-4" />
                Edit Project
              </Button>
            )}

            {showCreateJobButton && projectId && (
              <Link
                className="inline-flex items-center justify-center gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90 text-white h-9 text-sm px-5 rounded-lg transition-colors duration-200 font-medium shadow-sm"
                href="/projects/[id]/create-job"
                as={`/projects/${projectId}/create-job`}
              >
                <Plus className="w-4 h-4" />
                Create Job
              </Link>
            )}
          </div>
        )}

        {/* Client Action Buttons - Grouped together */}
        {(showEditClientButton || showCreateClientUserButton) && (
          <div className="flex items-center gap-3">
            {showEditClientButton && onEditClientClick && (
              <Button
                variant="outline"
                size="sm"
                className="gap-2 text-gray-700 hover:text-gray-900 hover:bg-gray-50 border-gray-300 h-9 text-sm px-4 rounded-lg transition-colors duration-200 font-medium"
                onClick={onEditClientClick}
              >
                <Edit className="h-4 w-4" />
                Edit Client
              </Button>
            )}

            {showCreateClientUserButton && onCreateClientUserClick && (
              <Button
                size="sm"
                className="gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90 text-white h-9 text-sm px-5 rounded-lg transition-colors duration-200 font-medium shadow-sm"
                onClick={onCreateClientUserClick}
              >
                <Plus className="h-4 w-4" />
                Create User
              </Button>
            )}
          </div>
        )}

        {showCreateProviderButton && onCreateProviderClick && (
          <Button
            size="sm"
            className="gap-2 bg-[#00ab7d] hover:bg-[#00ab7d]/90"
            onClick={onCreateProviderClick}
          >
            <Plus className="h-4 w-4" />
            Create Provider
          </Button>
        )}

      </div>
    </header>
  )
}

