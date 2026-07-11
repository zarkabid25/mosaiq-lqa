"use client"

import { useState, useEffect } from 'react'

interface ClientDateProps {
  date: string
  format?: 'short' | 'long'
  className?: string
}

export function ClientDate({ date, format = 'short', className }: ClientDateProps) {
  const [formattedDate, setFormattedDate] = useState<string>('')
  const [isMounted, setIsMounted] = useState(false)

  useEffect(() => {
    setIsMounted(true)
    
    try {
      const dateObj = new Date(date)
      
      if (format === 'short') {
        setFormattedDate(dateObj.toLocaleDateString('en-US', {
          year: 'numeric',
          month: 'short',
          day: 'numeric'
        }))
      } else {
        setFormattedDate(dateObj.toLocaleDateString('en-US', {
          year: 'numeric',
          month: 'long',
          day: 'numeric',
          hour: '2-digit',
          minute: '2-digit'
        }))
      }
    } catch (error) {
      setFormattedDate('Invalid Date')
    }
  }, [date, format])

  if (!isMounted) {
    // Return a placeholder that matches the expected format during SSR
    return (
      <span className={className} suppressHydrationWarning>
        <div className="flex items-center gap-1">
          <div className="animate-spin rounded-full h-3 w-3 border-b border-gray-400"></div>
          <span>Loading date...</span>
        </div>
      </span>
    )
  }

  return (
    <span className={className}>
      {formattedDate}
    </span>
  )
}
