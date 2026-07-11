"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Switch } from "@/components/ui/switch"

interface TermBaseConfigProps {
  isActive: boolean
  onToggle: (checked: boolean) => void
  project: {
    id: number
    client: {
      id: number
    }
    source_languages: Array<{ id: number; name: string; code: string }>
    target_languages: Array<{ id: number; name: string; code: string }>
  }
}

export function TermBaseConfig({ isActive, onToggle, project }: TermBaseConfigProps) {
  const sourceLanguage = project?.source_languages?.[0]
  const targetLanguage = project?.target_languages?.[0]

  return (
    <Card className="overflow-hidden rounded-[10px] border border-[rgba(8,31,64,0.05)] bg-[rgba(8,31,64,0.02)] shadow-none">
      <CardHeader className="px-4 py-4">
        <div className="flex items-start justify-between gap-4">
          <div className="flex flex-col items-start justify-center gap-[10px]">
            <CardTitle className="text-[13px] font-semibold leading-normal text-[#081f40]">
              Enable term base
            </CardTitle>
            <p className="text-[12px] leading-normal text-[#526279]">
              Use terminology database for enhanced translation accuracy
            </p>
          </div>
          <Switch
            checked={isActive}
            onCheckedChange={onToggle}
            className="h-5 w-[37px] border-0 bg-[#e5e5e5] data-[state=checked]:bg-[#1faa73] data-[state=unchecked]:bg-[#e5e5e5] [&>span]:h-4 [&>span]:w-4 [&>span]:bg-white [&>span]:shadow-none [&>span[data-state=checked]]:translate-x-[17px] [&>span[data-state=unchecked]]:translate-x-0"
          />
        </div>
      </CardHeader>
      {isActive && (
        <CardContent className="space-y-4 border-t border-[rgba(8,31,64,0.05)] bg-white px-4 py-5">
          {(!project || !project.client || !sourceLanguage || !targetLanguage) && (
            <div className="rounded-[10px] border border-yellow-200 bg-yellow-50 px-4 py-3 text-sm text-yellow-700">
                <strong>Warning:</strong> Project information is incomplete. Please ensure the project has client information and both source and target languages configured.
            </div>
          )}
        </CardContent>
      )}
    </Card>
  )
}
