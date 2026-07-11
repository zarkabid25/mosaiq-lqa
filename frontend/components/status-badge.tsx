import { Badge } from "@/components/ui/badge"

interface StatusBadgeProps {
  status: "pending" | "in-progress" | "review" | "completed" | "on-hold" | "draft"
}

export function StatusBadge({ status }: StatusBadgeProps) {
  const normalized = String(status || '').toLowerCase().replace(/_/g, '-')

  // Match job details stage chip styling
  const getChipClasses = (s: string) => {
    if (s === 'completed') {
      return 'bg-[rgba(5,150,105,0.12)] text-[#065f46] border-[rgba(5,150,105,0.35)]'
    }
    if (s === 'in-progress') {
      return 'bg-[rgba(59,130,246,0.12)] text-[#1e3a8a] border-[rgba(59,130,246,0.35)]'
    }
    if (s === 'draft') {
      return 'bg-[rgba(107,114,128,0.12)] text-[#374151] border-[rgba(107,114,128,0.35)]'
    }
    // pending/review/on-hold -> pending-style
    return 'bg-[rgba(247,206,70,0.15)] text-[#8a6b11] border-[rgba(247,206,70,0.45)]'
  }

  const label = (normalized || 'pending').replace('-', ' ')
  const cls = getChipClasses(normalized)

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] tracking-wide border ${cls}`}
      style={{ letterSpacing: '0.2px' }}
    >
      {label}
    </span>
  )
}
