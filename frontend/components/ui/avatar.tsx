import React, { useMemo } from 'react'
import { cn } from '@/lib/utils'

interface AvatarProps {
  name: string
  className?: string
}

// Global counter to ensure each avatar gets a different color
let avatarCounter = 0

// Generate a different color for each avatar instance
const getUniqueBackgroundColor = (): string => {
  const colors = [
    'bg-red-500',
    'bg-blue-500', 
    'bg-green-500',
    'bg-yellow-500',
    'bg-purple-500',
    'bg-pink-500',
    'bg-indigo-500',
    'bg-teal-500',
    'bg-orange-500',
    'bg-cyan-500',
    'bg-lime-500',
    'bg-emerald-500',
    'bg-violet-500',
    'bg-amber-500',
    'bg-rose-500',
    'bg-sky-500',
    'bg-fuchsia-500',
    'bg-slate-500',
    'bg-stone-500',
    'bg-zinc-500'
  ]
  
  // Assign colors sequentially to ensure each avatar is different
  const colorIndex = avatarCounter % colors.length
  avatarCounter++
  return colors[colorIndex]
}

export function Avatar({ name, className }: AvatarProps) {
  const firstLetter = name.charAt(0).toUpperCase()
  const bgColor = useMemo(() => getUniqueBackgroundColor(), [])
  
  return (
    <div 
      className={cn(
        'w-8 h-8 rounded-full flex items-center justify-center text-white text-sm font-medium',
        bgColor,
        className
      )}
    >
      {firstLetter}
    </div>
  )
}