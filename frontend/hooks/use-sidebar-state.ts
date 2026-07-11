import { useState, useEffect } from 'react'

const SIDEBAR_STORAGE_KEY = 'sidebar-open'

/**
 * Custom hook to manage sidebar open/closed state with localStorage persistence
 * @param defaultValue - Default value if no stored value exists (defaults to true)
 * @returns A tuple with the current state and a function to update it
 */
export function useSidebarState(defaultValue: boolean = true) {
  // Initialize state from localStorage, default to defaultValue if not found
  const [sidebarOpen, setSidebarOpen] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      const stored = localStorage.getItem(SIDEBAR_STORAGE_KEY)
      return stored !== null ? stored === 'true' : defaultValue
    }
    return defaultValue
  })

  // Save sidebar state to localStorage whenever it changes
  useEffect(() => {
    if (typeof window !== 'undefined') {
      localStorage.setItem(SIDEBAR_STORAGE_KEY, String(sidebarOpen))
    }
  }, [sidebarOpen])

  // Toggle function for convenience
  const toggleSidebar = () => {
    setSidebarOpen((prev) => !prev)
  }

  return {
    sidebarOpen,
    setSidebarOpen,
    toggleSidebar,
  }
}
