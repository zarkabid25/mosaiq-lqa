"use client"

import { ArrowLeft } from "lucide-react"

interface ClientHeaderProps {
  client?: {
    id: number
    name: string
  } | null
  onBack: () => void
  onAddUser?: () => void
  onEdit?: () => void
  onPricing?: () => void
  hidePricingByDefault?: boolean
}

export function ClientHeader({ client, onBack, onPricing, hidePricingByDefault = false }: ClientHeaderProps) {
  return (
    <header className="w-full bg-white border-b border-[rgba(8,31,64,0.06)]">
      <div className="flex items-center justify-between px-5 py-[10px]">
        <div className="flex items-center gap-4">
          <button
            type="button"
            onClick={onBack}
            className="flex items-center justify-center w-6 h-6 rounded-full bg-[rgba(8,31,64,0.04)] text-[#081f40] hover:bg-[rgba(8,31,64,0.08)] transition-colors cursor-pointer shrink-0"
            aria-label="Go back"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <span className="font-semibold text-[16px] text-[#081f40] leading-normal tracking-normal whitespace-nowrap">
            {client?.name || "Client"}
          </span>
        </div>
        <button
          type="button"
          onClick={onPricing}
          className={`flex items-center justify-center gap-2 w-[96px] h-[36px] bg-[#f7f8f9] border-[1.3px] border-[rgba(8,31,64,0.03)] rounded-[8px] pl-3 pr-4 py-[13px] overflow-hidden shrink-0 cursor-pointer hover:bg-[#edeef0] transition-opacity transition-colors ${
            hidePricingByDefault ? "opacity-0 hover:opacity-100" : ""
          }`}
        >
          <img src="/dollar-svg.svg" alt="" aria-hidden="true" className="h-[14px] w-[14px] shrink-0" />
          <span className="font-medium text-[13px] text-[rgba(8,31,64,0.8)] leading-normal tracking-[0.5px] whitespace-nowrap">
            Pricing
          </span>
        </button>
      </div>
    </header>
  )
}
