"use client"

import * as React from "react"

import { Input } from "@/components/ui/input"

/**
 * Numeric text input that reliably accepts decimals (e.g. `7.5`).
 *
 * A plain controlled `<input value={someNumber}>` with `Number()` coercion drops
 * the decimal point while typing: typing "7." coerces to `7`, the controlled
 * re-render rewrites the box to "7", and the "." can never stick. This wrapper
 * keeps an internal raw-text buffer so partial values ("7.", ".5") survive, accepts
 * a comma as the decimal separator (7,5 → 7.5), and emits the parsed number — or
 * "" when empty — to the parent. Parent state stays `number | ""`.
 */
function sanitizeDecimal(raw: string): string {
  // Comma → dot, drop everything that isn't a digit or dot.
  const normalized = raw.replace(/,/g, ".").replace(/[^\d.]/g, "")
  const firstDot = normalized.indexOf(".")
  if (firstDot === -1) {
    return normalized
  }
  // Keep only the first dot.
  return (
    normalized.slice(0, firstDot + 1) +
    normalized.slice(firstDot + 1).replace(/\./g, "")
  )
}

function toValue(raw: string): number | "" {
  if (raw === "" || raw === ".") {
    return ""
  }
  const parsed = Number(raw)
  return Number.isFinite(parsed) ? parsed : ""
}

interface DecimalInputProps
  extends Omit<React.ComponentProps<typeof Input>, "value" | "onChange" | "type"> {
  value: number | ""
  onValueChange: (value: number | "") => void
}

export function DecimalInput({ value, onValueChange, ...props }: DecimalInputProps) {
  const [raw, setRaw] = React.useState<string>(value === "" ? "" : String(value))

  // Re-sync the buffer only when the parent value changes from the outside
  // (form reset / seeding an existing framework) — not for our own edits, so an
  // in-progress "7." is never clobbered.
  React.useEffect(() => {
    if (toValue(raw) !== value) {
      setRaw(value === "" ? "" : String(value))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value])

  return (
    <Input
      {...props}
      type="text"
      inputMode="decimal"
      value={raw}
      onChange={(e) => {
        const next = sanitizeDecimal(e.target.value)
        setRaw(next)
        onValueChange(toValue(next))
      }}
    />
  )
}
