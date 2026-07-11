"use client"

import React from 'react'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Trash2, Plus } from 'lucide-react'

interface LqaError {
  category: string
  severity: string
}

interface EditableErrorSectionProps {
  errors: LqaError[]
  isEditMode: boolean
  onAddError: () => void
  onRemoveError: (index: number) => void
  onUpdateError: (index: number, field: 'category' | 'severity', value: string) => void
}

const errorCategories = {
  "Accuracy": ["Mistranslation", "Omission", "Addition", "Untranslated"],
  "Terminology": ["Term inconsistency", "Term omission", "Inappropriate term"],
  "Grammar": ["Syntax", "Morphology", "Agreement", "Word order"],
  "Style": ["Tone/register", "Redundancy", "Ambiguity", "Awkwardness"],
  "Locale Conventions": ["Punctuation", "Date format", "Time format", "Number format", "Currency format"],
  "Formatting": ["Placeholder mismatch", "Tag mismatch", "Spacing", "Capitalization"]
}

const severityLevels = ["Minor", "Major", "Critical"]

export function EditableErrorSection({
  errors,
  isEditMode,
  onAddError,
  onRemoveError,
  onUpdateError
}: EditableErrorSectionProps) {
  return (
    <div className="bg-white rounded-lg border border-gray-200 p-4">
      <h3 className="text-sm font-medium text-gray-900 mb-3">Errors</h3>
      <div className="space-y-3">
        {errors.length > 0 ? (
          errors.map((error, index) => (
            <div key={index} className="flex flex-col gap-2 p-3 bg-yellow-50 border border-yellow-200 rounded-lg">
              <div className="flex items-center justify-between">
                <Badge variant="outline" className="bg-yellow-100 text-yellow-800">
                  ERROR {index + 1}
                </Badge>
                {isEditMode && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onRemoveError(index)}
                    className="h-6 w-6 p-0 text-red-600 hover:text-red-700"
                  >
                    <Trash2 className="h-3 w-3" />
                  </Button>
                )}
              </div>
              
              {/* Category Selector */}
              <select
                value={error.category}
                onChange={(e) => onUpdateError(index, 'category', e.target.value)}
                disabled={!isEditMode}
                className="w-full px-3 py-2 border border-gray-300 rounded text-sm bg-white disabled:bg-gray-100 disabled:text-gray-700"
              >
                <option value="">Select category...</option>
                {Object.entries(errorCategories).map(([mainCat, subCats]) => (
                  <optgroup key={mainCat} label={mainCat}>
                    {subCats.map(subCat => (
                      <option key={subCat} value={`${mainCat} - ${subCat}`}>
                        {subCat}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
              
              {/* Severity Selector */}
              <select
                value={error.severity}
                onChange={(e) => onUpdateError(index, 'severity', e.target.value)}
                disabled={!isEditMode}
                className="w-full px-3 py-2 border border-gray-300 rounded text-sm bg-white disabled:bg-gray-100 disabled:text-gray-700"
              >
                <option value="">Select severity...</option>
                {severityLevels.map(level => (
                  <option key={level} value={level}>{level}</option>
                ))}
              </select>
            </div>
          ))
        ) : (
          <div className="text-center text-gray-500 py-8">
            <p className="text-sm">No errors detected</p>
          </div>
        )}
        
        {/* Add Error Button */}
        {isEditMode && errors.length < 3 && (
          <Button
            variant="outline"
            size="sm"
            onClick={onAddError}
            className="w-full border-dashed border-gray-300 text-gray-600 hover:text-gray-800"
          >
            <Plus className="h-4 w-4 mr-2" />
            Add Error
          </Button>
        )}
      </div>
    </div>
  )
}
