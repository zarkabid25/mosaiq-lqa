"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { TermBase } from "@/services/jobService"
import { ClientDate } from "@/components/ClientDate"

interface ExistingTermBasesProps {
  isActive: boolean
  selectedTermBase: string
  onSelectTermBase: (value: string) => void
  availableTermBases: TermBase[]
  loadingTermBases: boolean
}

export function ExistingTermBases({ 
  isActive, 
  selectedTermBase, 
  onSelectTermBase, 
  availableTermBases, 
  loadingTermBases 
}: ExistingTermBasesProps) {
  if (!isActive) return null

  return (
    <Card className="overflow-hidden rounded-[10px] border border-[#f0f2f4] bg-white shadow-none">
      <CardHeader className="px-4 pb-0 pt-5">
        <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">Existing glossary</CardTitle>
        <p className="mt-1 text-[12px] text-[#526279]">
          Selecting a glossary will automatically set the source and target languages for this job
        </p>
      </CardHeader>
      <CardContent className="px-4 pb-5 pt-5">
        {loadingTermBases ? (
          <div className="flex h-9 items-center rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-3">
            <div className="mr-2 h-4 w-4 animate-spin rounded-full border-b-2 border-[#1faa73]"></div>
            <span className="text-[13px] text-[#526279]">Loading term bases...</span>
          </div>
        ) : availableTermBases.length > 0 ? (
          <Select value={selectedTermBase} onValueChange={onSelectTermBase}>
            <SelectTrigger 
              className="h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] text-left text-[13px] text-[#081f40] [&>svg]:hidden [&_svg]:hidden [&_[data-lucide]]:hidden [&_svg[data-lucide]]:hidden [&>div]:hidden"
              style={{ paddingRight: '12px' }}
            >
              <SelectValue placeholder="Choose an existing glossary" />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="clear">
                <div className="flex flex-col">
                  <span className="font-medium text-gray-500">-- Clear Selection --</span>
                  <span className="text-xs text-gray-400">Upload a new glossary file</span>
                </div>
              </SelectItem>
              {availableTermBases.map((termBase) => (
                <SelectItem key={termBase.id} value={termBase.id.toString()}>
                  <div className="flex flex-col">
                    <span className="font-medium">{termBase.name}</span>
                    <span className="text-xs text-gray-500">
                      {termBase.source_language} {termBase.target_language}
                    </span>
                    <span className="text-xs text-gray-400">
                      Created: <ClientDate date={termBase.created_at} format="short" /> by {termBase.created_by}
                    </span>
                  </div>
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <div className="rounded-[8px] border border-[#ececee] bg-[#fafbfb] p-3">
            <p className="text-[13px] text-[#526279]">No glossaries available for this language pair</p>
            <p className="mt-1 text-[12px] text-[#8e98a9]">Upload a glossary file to get started</p>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
