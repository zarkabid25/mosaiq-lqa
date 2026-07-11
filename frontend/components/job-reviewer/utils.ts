import { diffWords } from 'diff'

export const generateWordLevelDiff = (original: string, modified: string, trackChanges: boolean) => {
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
}

export const filterContextData = (data: string[][], sourceFilter: string, targetFilter: string) => {
  return data.slice(1).filter((row) => {
    const [id, source, target] = row
    const sourceMatch = source.toLowerCase().includes(sourceFilter.toLowerCase())
    const targetMatch = target.toLowerCase().includes(targetFilter.toLowerCase())
    return sourceMatch && targetMatch
  })
}

export const getKeyboardShortcuts = (
  currentSegmentIndex: number,
  totalSegments: number,
  isEditMode: boolean,
  hasChanges: boolean,
  handlers: {
    onPrevious: () => void
    onNext: () => void
    onAccept: () => void
    onReject: () => void
    onEdit: () => void
    onCancel: () => void
    onSubmit: () => void
  }
) => {
  return (e: KeyboardEvent) => {
    if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement || e.target instanceof HTMLSelectElement) {
      return
    }

    switch (e.key) {
      case 'ArrowLeft':
        e.preventDefault()
        if (currentSegmentIndex > 0) {
          handlers.onPrevious()
        }
        break
      case 'ArrowRight':
        e.preventDefault()
        if (currentSegmentIndex < totalSegments - 1) {
          handlers.onNext()
        }
        break
      case 'a':
      case 'A':
        if (!isEditMode) {
          e.preventDefault()
          handlers.onAccept()
        }
        break
      case 'r':
      case 'R':
        if (!isEditMode) {
          e.preventDefault()
          handlers.onReject()
        }
        break
      case 'e':
      case 'E':
        if (!isEditMode) {
          e.preventDefault()
          handlers.onEdit()
        }
        break
      case 'Escape':
        if (isEditMode) {
          e.preventDefault()
          handlers.onCancel()
        }
        break
      case 'Enter':
        if (isEditMode && hasChanges) {
          e.preventDefault()
          handlers.onSubmit()
        }
        break
    }
  }
} 