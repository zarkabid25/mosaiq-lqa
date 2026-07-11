"use client"

import React from 'react'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Trash2, Plus } from 'lucide-react'

interface Error {
  category: string
  severity: string
}

interface ErrorSectionProps {
  errors: Error[]
  isEditMode: boolean
  onAddError: () => void
  onRemoveError: (index: number) => void
  onUpdateError: (index: number, field: 'category' | 'severity', value: string) => void
}

const errorCategories = {
  "Accuracy": ["Mistranslation", "Omission", "Addition"],
  "Terminology": ["Term inconsistency", "Term omission"],
  "Grammar": ["Syntax", "Morphology"],
  "Style": ["Tone/register", "Redundancy", "Ambiguity"],
  "Locale Conventions": ["Punctuation", "Date format", "Time format", "Number format"],
  "Formatting": ["Placeholder mismatch", "Tag mismatch"]
}

const severityLevels = ["Neutral", "Minor", "Major", "Critical"]

export function ErrorSection({
  errors,
  isEditMode,
  onAddError,
  onRemoveError,
  onUpdateError
}: ErrorSectionProps) {
  return (
    <Card className="h-full flex flex-col">
      <CardHeader className="pb-3 flex-shrink-0">
        <CardTitle className="text-lg">Errors</CardTitle>
      </CardHeader>
      <CardContent className="flex-1 overflow-y-auto">
        <div className="space-y-3">
          {errors.map((error, index) => (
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
              <select
                value={error.category}
                onChange={(e) => onUpdateError(index, 'category', e.target.value)}
                disabled={!isEditMode}
                className="w-full px-3 py-2 border border-gray-300 rounded text-sm bg-white disabled:bg-gray-100"
              >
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
              <select
                value={error.severity}
                onChange={(e) => onUpdateError(index, 'severity', e.target.value)}
                disabled={!isEditMode}
                className="w-full px-3 py-2 border border-gray-300 rounded text-sm bg-white disabled:bg-gray-100"
              >
                {severityLevels.map(level => (
                  <option key={level} value={level}>{level}</option>
                ))}
              </select>
            </div>
          ))}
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
      </CardContent>
    </Card>
  )
}
