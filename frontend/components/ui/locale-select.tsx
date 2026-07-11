"use client"

import * as React from "react"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { LocaleCodeEnum, getLocaleSelectOptions, getLocaleOption, type LocaleOptionInterface } from "@/types/locale"

interface LocaleSelectProps {
  value?: string | LocaleCodeEnum
  onValueChange: (value: LocaleCodeEnum) => void
  placeholder?: string
  disabled?: boolean
  className?: string
  showFlag?: boolean
}

export function LocaleSelect({ 
  value, 
  onValueChange, 
  placeholder = "Select locale", 
  disabled = false,
  className,
  showFlag = true 
}: LocaleSelectProps) {
  const localeOptions = getLocaleSelectOptions()
  const selectedOption = value ? getLocaleOption(value as string) : null

  return (
    <Select
      value={value as string}
      onValueChange={(newValue) => onValueChange(newValue as LocaleCodeEnum)}
      disabled={disabled}
    >
      <SelectTrigger className={className}>
        <SelectValue placeholder={placeholder}>
          {selectedOption && (
            <div className="flex items-center gap-2">
              {showFlag && <span>{selectedOption.flag}</span>}
              <span>{selectedOption.label}</span>
            </div>
          )}
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        {localeOptions.map((option) => (
          <SelectItem key={option.value} value={option.value}>
            <div className="flex items-center gap-2">
              {showFlag && <span>{option.flag}</span>}
              <span>{option.label}</span>
            </div>
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

// Grouped version for better UX with many options
export function GroupedLocaleSelect({ 
  value, 
  onValueChange, 
  placeholder = "Select locale", 
  disabled = false,
  className,
  showFlag = true 
}: LocaleSelectProps) {
  const localeOptions = getLocaleSelectOptions()
  const selectedOption = value ? getLocaleOption(value as string) : null

  // Group locales by language
  const groupedOptions = localeOptions.reduce((groups, option) => {
    const language = option.value.split('_')[0].toUpperCase()
    if (!groups[language]) {
      groups[language] = []
    }
    groups[language].push(option)
    return groups
  }, {} as Record<string, LocaleOptionInterface[]>)

  return (
    <Select
      value={value as string}
      onValueChange={(newValue) => onValueChange(newValue as LocaleCodeEnum)}
      disabled={disabled}
    >
      <SelectTrigger className={className}>
        <SelectValue placeholder={placeholder}>
          {selectedOption && (
            <div className="flex items-center gap-2">
              {showFlag && <span>{selectedOption.flag}</span>}
              <span>{selectedOption.label}</span>
            </div>
          )}
        </SelectValue>
      </SelectTrigger>
      <SelectContent>
        {Object.entries(groupedOptions).map(([language, options]) => (
          <div key={language}>
            <div className="px-2 py-1.5 text-sm font-semibold text-gray-500 border-b">
              {language}
            </div>
            {options.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                <div className="flex items-center gap-2">
                  {showFlag && <span>{option.flag}</span>}
                  <span>{option.label}</span>
                </div>
              </SelectItem>
            ))}
          </div>
        ))}
      </SelectContent>
    </Select>
  )
}
