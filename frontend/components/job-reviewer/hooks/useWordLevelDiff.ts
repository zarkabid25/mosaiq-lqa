"use client"

import { useCallback } from 'react'
import { diffWords } from 'diff'

export function useWordLevelDiff() {
  const generateWordLevelDiff = useCallback((original: string, modified: string, trackChanges: boolean = true) => {
    const safeOriginal = original || ""
    const safeModified = modified || ""

    if (!trackChanges || safeOriginal === safeModified) {
      return safeModified
    }

    const parts = diffWords(safeOriginal, safeModified)
    const html = parts.map(part => {
      const text = part.value
      if (part.added) {
        return `<span class="bg-green-100 text-green-800 px-1 rounded font-medium" title="Added">${text}</span>`
      }
      if (part.removed) {
        return `<span class="bg-red-100 text-red-600 line-through px-1 rounded" title="Removed">${text}</span>`
      }
      return text
    }).join("")

    return html
  }, [])

  return { generateWordLevelDiff }
}
