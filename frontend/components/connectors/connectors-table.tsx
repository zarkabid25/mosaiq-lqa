"use client"

import type React from "react"
import { Settings } from "lucide-react"
import { ClientDate } from "@/components/ClientDate"
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { StatusToggle } from "@/components/connectors/status-toggle"
import { Connector } from "@/components/connectors/types"

interface ConnectorsTableProps {
  connectors: Connector[]
  onToggleStatus: (connectorId: string, isEnabled: boolean) => void
  onConfigure: (connector: Connector) => void
  /** When false, the Action (configure) buttons are hidden — only fully-permissioned users see them. */
  canConfigure: boolean
}

const headerCellClass =
  "px-5 text-left align-middle text-[12px] font-medium uppercase tracking-[0.04em] text-[rgba(8,31,64,0.7)]"

const dataCellClass = "px-5 align-middle text-[13px] text-[#081F40]"

const actionButtonClass =
  "flex h-7 w-7 items-center justify-center rounded-lg border border-transparent text-[#344054] transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)]"

function RowActionButton({
  onClick,
  label,
  tooltip,
  children,
}: {
  onClick: () => void
  label: string
  tooltip: string
  children: React.ReactNode
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button type="button" onClick={onClick} aria-label={label} className={actionButtonClass}>
          {children}
        </button>
      </TooltipTrigger>
      <TooltipContent
        side="top"
        sideOffset={8}
        className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
      >
        {tooltip}
        <TooltipArrow className="fill-[#262626]" />
      </TooltipContent>
    </Tooltip>
  )
}

export function ConnectorsTable({
  connectors,
  onToggleStatus,
  onConfigure,
  canConfigure,
}: ConnectorsTableProps) {
  return (
    <TooltipProvider delayDuration={150}>
      <div
        className="overflow-hidden rounded-xl border bg-white"
        style={{ borderColor: "rgba(28,51,84,0.06)" }}
      >
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse">
            <colgroup>
              <col className="w-[40%]" />
              <col className="w-[24%]" />
              <col className="w-[18%]" />
              <col className="w-[18%]" />
            </colgroup>
            <thead>
              <tr
                className="bg-[#F7F8F9]"
                style={{ borderBottom: "1px solid rgba(28,51,84,0.06)", height: 44 }}
              >
                <th className={headerCellClass}>Providers</th>
                <th className={headerCellClass}>Updated At</th>
                <th className={headerCellClass}>Status</th>
                <th className={headerCellClass}>Action</th>
              </tr>
            </thead>
            <tbody>
              {connectors.length === 0 ? (
                <tr>
                  <td colSpan={4} className="px-5 py-14 text-center text-[13px] text-[rgba(8,31,64,0.7)]">
                    No connectors found.
                  </td>
                </tr>
              ) : (
                connectors.map((connector) => (
                  <tr
                    key={connector.id}
                    className="group bg-white transition-colors duration-150 last:border-b-0"
                    style={{ borderBottom: "1px solid rgba(8,31,64,0.04)", height: 52 }}
                    onMouseEnter={(e) => {
                      (e.currentTarget as HTMLElement).style.backgroundColor = "rgba(31, 170, 115, 0.04)"
                    }}
                    onMouseLeave={(e) => {
                      (e.currentTarget as HTMLElement).style.backgroundColor = ""
                    }}
                  >
                    <td className={cn(dataCellClass, "font-medium")} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      {connector.name}
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <ClientDate date={connector.updatedAt} format="short" />
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      <StatusToggle
                        checked={connector.isEnabled}
                        label={`Toggle ${connector.name}`}
                        onPressedChange={(nextValue) => onToggleStatus(connector.id, nextValue)}
                      />
                    </td>
                    <td className={dataCellClass} style={{ paddingTop: 14, paddingBottom: 14 }}>
                      {canConfigure ? (
                        <div className="flex items-center gap-1">
                          <RowActionButton
                            onClick={() => onConfigure(connector)}
                            label={`Configure ${connector.name}`}
                            tooltip="Configure"
                          >
                            <Settings className="h-[15px] w-[15px]" strokeWidth={1.7} />
                          </RowActionButton>
                        </div>
                      ) : null}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </TooltipProvider>
  )
}
