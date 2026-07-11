'use client'

import { useEffect, useMemo } from 'react'
import { useRouter } from 'next/navigation'
import { useAppSelector } from '@/store/hooks'

interface UseSessionOptions {
    /**
     * If true, redirects to /login if not authenticated
     * @default false
     */
    requireAuth?: boolean

    /**
     * If provided, redirects to /unauthorized if user role doesn't match
     */
    allowedRoles?: string[]

    /**
     * If true, returns null while checking authentication
     * @default false
     */
    returnNullWhileLoading?: boolean
}

interface SessionData {
    isAuthenticated: boolean
    token: string | null
    user: {
        id: number
        email: string
        first_name: string | null
        last_name: string | null
        display_name: string
        role: string
        date_joined: string
        is_staff: boolean
        client_id?: number
    } | null
    refreshToken: string | null
}

interface UseSessionReturn {
    session: SessionData
    isLoading: boolean | string | null
    isAuthenticated: boolean
    user: SessionData['user']
    token: string | null
    hasRole: (role: string) => boolean
    hasAnyRole: (roles: string[]) => boolean
}

export function useSession(options: UseSessionOptions = {}): UseSessionReturn {
    const {
        requireAuth = false,
        allowedRoles,
        returnNullWhileLoading = false
    } = options

    const router = useRouter()
    const { isAuthenticated, token, user, refreshToken } = useAppSelector(
        (state) => state.auth
    )

    // Check if we're still loading (e.g., during hydration)
    const isLoading = useMemo(() => {
        // If we have a token in localStorage but Redux isn't hydrated yet
        if (typeof window !== 'undefined') {
            const hasStoredToken = localStorage.getItem('token')
            return hasStoredToken && !isAuthenticated
        }
        return false
    }, [isAuthenticated])

    // Handle authentication redirects
    useEffect(() => {
        if (isLoading) return

        if (requireAuth && (!isAuthenticated || !token)) {
            router.replace('/login')
            return
        }

        if (
            requireAuth &&
            allowedRoles &&
            allowedRoles.length > 0 &&
            (!user?.role || !allowedRoles.includes(user.role))
        ) {
            router.replace('/unauthorized')
            return
        }
    }, [isAuthenticated, token, user?.role, requireAuth, allowedRoles, router, isLoading])

    // Helper functions
    const hasRole = (role: string): boolean => {
        return user?.role === role
    }

    const hasAnyRole = (roles: string[]): boolean => {
        return user?.role ? roles.includes(user.role) : false
    }

    const session: SessionData = {
        isAuthenticated,
        token,
        user,
        refreshToken
    }

    return {
        session,
        isLoading,
        isAuthenticated: !!isAuthenticated && !!token,
        user,
        token,
        hasRole,
        hasAnyRole
    }
}

