"use client"

import * as React from "react"
import { ChevronDown, ChevronsUpDown, X, Loader2 } from "lucide-react"
import { cn } from "@/lib/utils"
import { Button } from "@/components/ui/button"
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command"
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover"
import { Badge } from "@/components/ui/badge"

interface Option {
  value: string
  label: string | React.ReactNode
  badgeLabel?: string | React.ReactNode
}

interface MultiSelectProps {
  options: Option[]
  value: string[]
  onChange: (value: string[]) => void
  placeholder?: string
  className?: string
  id?: string
  onSearch?: (searchQuery: string) => void
  searchValue?: string
  onScroll?: (e: React.UIEvent<HTMLDivElement>) => void
  isLoading?: boolean
  hasMore?: boolean
  disabled?: boolean
  /** 'neutral' = light grey chips with dark text (Figma edit modal); 'primary' = green chips */
  badgeVariant?: 'neutral' | 'primary'
  /** When true, badges render below the select input instead of inside it */
  badgesBelow?: boolean
  /** When true, use single ChevronDown icon instead of ChevronsUpDown (matches Figma dropdown style) */
  chevronDown?: boolean
  /** When false, hide the dropdown search row */
  searchable?: boolean
}

export function MultiSelect({
  options,
  value,
  onChange,
  placeholder = "Select options...",
  className,
  id,
  onSearch,
  searchValue = "",
  onScroll,
  isLoading = false,
  hasMore = false,
  disabled = false,
  badgeVariant = 'primary',
  badgesBelow = false,
  chevronDown = false,
  searchable = true,
}: MultiSelectProps) {
  const [open, setOpen] = React.useState(false)
  const searchInputRef = React.useRef<HTMLInputElement>(null)

  const handleSelect = (selectedValue: string) => {
    const wasSelected = value.includes(selectedValue)
    if (wasSelected) {
      onChange(value.filter((item) => item !== selectedValue))
    } else {
      onChange([...value, selectedValue])
    }

    // Refocus the search input after selection so user can continue searching
    setTimeout(() => {
      searchInputRef.current?.focus()
    }, 0)
  }

  const handleRemove = (valueToRemove: string, event: React.MouseEvent) => {
    event.preventDefault()
    event.stopPropagation()
    onChange(value.filter((item) => item !== valueToRemove))
  }

  const selectedOptions = options.filter((option) => value.includes(option.value))

  const renderCheckbox = (isSelected: boolean) => (
    <span
      className={cn(
        "relative inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border bg-white",
        isSelected ? "border-[#667085]" : "border-[#98A2B3]"
      )}
    >
      {isSelected ? (
        <span
          aria-hidden="true"
          className="h-[6px] w-[6px] rounded-[1px] bg-[#667085]"
        />
      ) : null}
    </span>
  )

  const badgeContent = (
    <>
      {selectedOptions.map((option) => (
        <Badge
          key={option.value}
          variant="secondary"
          className={cn(
            badgeVariant === 'neutral'
              ? "h-[28px] rounded-[100px] border border-[rgba(28,51,84,0.08)] bg-[rgba(28,51,84,0.03)] px-[10px] py-[4px] text-[12px] font-normal leading-[20px] text-[#081F40]"
              : "text-xs px-2 py-0.5 bg-[#00A875]/10 text-[#00A875] border border-[#00A875]/20 rounded-full"
          )}
          style={badgeVariant === 'neutral' ? { fontFamily: 'Inter, sans-serif', gap: '4px' } : undefined}
        >
          {option.badgeLabel ?? option.label}
          <span
            className={cn("ring-offset-background rounded-full outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2", badgeVariant === 'neutral' ? "ml-0" : "ml-1")}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                handleRemove(option.value, e as any)
              }
            }}
            onMouseDown={(e) => {
              e.preventDefault()
              e.stopPropagation()
            }}
            onClick={(e) => handleRemove(option.value, e)}
          >
            <X className={cn(badgeVariant === 'neutral' ? "h-[14px] w-[14px] shrink-0 text-[#081F40]" : "h-3 w-3 shrink-0 text-muted-foreground hover:text-foreground")} />
          </span>
        </Badge>
      ))}
    </>
  )

  return (
    <div className={cn("w-full", badgesBelow && "flex flex-col gap-2")}>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            id={id}
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className={cn(
              "w-full justify-between rounded-[8px] border border-[#ECECEE] bg-[#FAFBFB] px-[10px] py-2 text-[13px] font-normal text-[#081F40] shadow-none hover:bg-[#FAFBFB] hover:text-[#081F40]",
              open && "border-[#1FAA73]",
              badgesBelow ? "h-9" : "min-h-9",
              className
            )}
            disabled={disabled}
          >
            {badgesBelow ? (
              <span className={cn("flex-1 text-left text-[13px]", selectedOptions.length === 0 ? "text-[#818D9D]" : "text-[#081F40]")}>
                {placeholder}
              </span>
            ) : (
              <div className={cn("flex flex-wrap flex-1 max-h-32 overflow-y-auto pr-2", badgeVariant === 'neutral' ? "gap-2.5" : "gap-1")}>
                {selectedOptions.length > 0 ? badgeContent : (
                  <span className="text-muted-foreground text-sm">{placeholder}</span>
                )}
              </div>
            )}
            {chevronDown ? (
              <ChevronDown className={cn("h-[14px] w-[14px] shrink-0 text-[#081F40] transition-transform", open && "rotate-180")} />
            ) : (
              <ChevronsUpDown className="mt-0.5 h-4 w-4 shrink-0 opacity-50" />
            )}
          </Button>
        </PopoverTrigger>
        <PopoverContent
          align="start"
          className="w-[var(--radix-popover-trigger-width)] rounded-[8px] border border-[#ECECEE] bg-white p-0 shadow-[0px_4px_10px_0px_rgba(0,0,0,0.03),0px_18px_18px_0px_rgba(0,0,0,0.03),0px_40px_24px_0px_rgba(0,0,0,0.02),0px_71px_28px_0px_rgba(0,0,0,0.01),0px_111px_31px_0px_rgba(0,0,0,0)]"
          style={{ zIndex: 9999 }}
          onWheel={(e) => e.stopPropagation()}
        >
          <Command shouldFilter={false} className="rounded-[8px] bg-white">
            {searchable ? (
              <CommandInput
                ref={searchInputRef}
                placeholder="Search languages..."
                className="h-9"
                value={searchValue}
                onValueChange={onSearch}
              />
            ) : null}
            <CommandList
              className="max-h-[144px] overflow-y-auto"
              style={{ maxHeight: '144px' }}
              onScroll={onScroll}
            >
              <CommandEmpty className="py-8 text-center text-[13px] text-[rgba(8,31,64,0.8)]">
                No languages found.
              </CommandEmpty>
              <CommandGroup className="p-1">
                {options.map((option) => {
                  const isSelected = value.includes(option.value)
                  return (
                    <CommandItem
                      key={option.value}
                      value={option.value}
                      onSelect={() => handleSelect(option.value)}
                      className={cn(
                        "h-[34px] cursor-pointer gap-2 rounded-none px-3 py-0 text-[13px] text-[rgba(8,31,64,0.8)] aria-selected:bg-transparent data-[selected=true]:bg-transparent",
                        isSelected && "bg-[rgba(31,170,115,0.06)]"
                      )}
                    >
                      {renderCheckbox(isSelected)}
                      {option.label}
                    </CommandItem>
                  )
                })}
                {isLoading && hasMore && (
                  <div className="flex items-center justify-center p-2">
                    <Loader2 className="h-4 w-4 animate-spin text-gray-500" />
                    <span className="ml-2 text-sm text-gray-500">Loading more...</span>
                  </div>
                )}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {badgesBelow && selectedOptions.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {badgeContent}
        </div>
      )}
    </div>
  )
}
