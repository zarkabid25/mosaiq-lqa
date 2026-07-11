"use client"

import { cn } from "@/lib/utils"

/**
 * Small pill switch used for the connection Status.
 * Mirrors the toggle in the Access Token table so the two tabs stay visually identical.
 */
export function StatusToggle({
  checked,
  onPressedChange,
  disabled = false,
  label,
}: {
  checked: boolean
  onPressedChange: (checked: boolean) => void
  disabled?: boolean
  label?: string
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onPressedChange(!checked)}
      className={cn(
        "relative h-4 w-[27px] rounded-full transition-colors",
        checked ? "bg-[#1FAA73]" : "bg-[#D7DEE7]",
        disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer"
      )}
    >
      <span
        className={cn(
          "absolute top-[2px] h-3 w-3 rounded-full bg-white shadow-[0px_1px_2px_rgba(8,31,64,0.18)] transition-all",
          checked ? "left-[13px]" : "left-[2px]"
        )}
      />
    </button>
  )
}
