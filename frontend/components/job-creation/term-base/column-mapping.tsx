"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Save } from "lucide-react"
import { getUniqueStrings } from "@/lib/tabular-file"

interface ColumnMappingProps {
  isActive: boolean
  file: File | null
  headers: string[]
  sourceHeader: string
  targetHeader: string
  uploading: boolean
  onSourceHeaderChange: (value: string) => void
  onTargetHeaderChange: (value: string) => void
  onSaveTemplate: () => void
  saveError?: string
  saveSuccess?: boolean
}

export function ColumnMapping({ 
  isActive, 
  file, 
  headers, 
  sourceHeader, 
  targetHeader, 
  uploading, 
  onSourceHeaderChange, 
  onTargetHeaderChange, 
  onSaveTemplate,
  saveError,
  saveSuccess
}: ColumnMappingProps) {
  if (!isActive || !file) return null

  const uniqueHeaders = getUniqueStrings(headers)

  return (
    <Card className="overflow-hidden rounded-[10px] border border-[#f0f2f4] bg-white shadow-none">
      <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-[rgba(8,31,64,0.02)] px-4 py-[14px]">
        <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">Column mapping</CardTitle>
      </CardHeader>
      <CardContent className="space-y-5 px-4 py-5">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">Source column*</Label>
            {headers.length > 0 ? (
              <Select value={sourceHeader} onValueChange={onSourceHeaderChange}>
                <SelectTrigger className="mt-1 h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40]">
                  <SelectValue placeholder="Select source column" />
                </SelectTrigger>
                <SelectContent>
                  {uniqueHeaders.map((header) => (
                    <SelectItem key={header} value={header}>
                      {header}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="mt-1 flex h-9 items-center rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-3">
                <div className="mr-2 h-4 w-4 animate-spin rounded-full border-b-2 border-[#1faa73]"></div>
                <span className="text-[13px] text-[#526279]">Loading columns...</span>
              </div>
            )}
          </div>

          <div>
            <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">Target column*</Label>
            {headers.length > 0 ? (
              <Select value={targetHeader} onValueChange={onTargetHeaderChange}>
                <SelectTrigger className="mt-1 h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40]">
                  <SelectValue placeholder="Select target column" />
                </SelectTrigger>
                <SelectContent>
                  {uniqueHeaders.map((header) => (
                    <SelectItem key={header} value={header}>
                      {header}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="mt-1 flex h-9 items-center rounded-[8px] border border-[#ececee] bg-[#fafbfb] px-3">
                <div className="mr-2 h-4 w-4 animate-spin rounded-full border-b-2 border-[#1faa73]"></div>
                <span className="text-[13px] text-[#526279]">Loading columns...</span>
              </div>
            )}
          </div>
        </div>

        {/* Save Template Button */}
        <div className="border-t border-[rgba(8,31,64,0.05)] pt-4 text-right">
          <Button
            className="h-[34px] rounded-[8px] bg-[#1faa73] px-3 text-[13px] font-medium text-white hover:bg-[#189764]"
            onClick={onSaveTemplate}
            disabled={!sourceHeader || !targetHeader || uploading || headers.length === 0}
          >
            <Save className="mr-2 h-4 w-4" />
            {uploading ? "Uploading..." : headers.length === 0 ? "Loading columns..." : "Save glossary"}
          </Button>
          {saveError && (
            <div className="mt-2 rounded-[8px] border border-red-200 bg-red-50 px-4 py-2 text-left text-xs text-red-700">
              {saveError}
            </div>
          )}
          {saveSuccess && (
            <div className="mt-2 rounded-[8px] border border-green-200 bg-green-50 px-4 py-2 text-left text-xs text-green-700">
              Glossary config saved successfully!
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  )
}
