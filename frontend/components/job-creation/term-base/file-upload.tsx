"use client"

import { useRef } from "react"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Upload, FileText, X } from "lucide-react"

interface FileUploadProps {
  isActive: boolean
  file: File | null
  uploading: boolean
  uploadProgress?: number
  uploadedFileId?: string | number
  onFileSelect: (file: File) => void
  onRemoveFile: () => void
}

export function FileUpload({ 
  isActive, 
  file, 
  uploading, 
  uploadProgress = 0,
  uploadedFileId, 
  onFileSelect, 
  onRemoveFile 
}: FileUploadProps) {
  const fileInputRef = useRef<HTMLInputElement>(null)
  
  if (!isActive) return null

  const handleFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files?.[0]) {
      onFileSelect(e.target.files[0])
    }
  }

  const handleRemoveFile = () => {
    // Reset the file input value
    if (fileInputRef.current) {
      fileInputRef.current.value = ""
    }
    onRemoveFile()
  }

  return (
    <Card className="overflow-hidden rounded-[10px] border border-[#f0f2f4] bg-white shadow-none">
      <CardHeader className="px-4 pb-0 pt-5">
        <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">Upload glossary</CardTitle>
      </CardHeader>
      <CardContent className="px-4 pb-5 pt-5">
        {!file ? (
          <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] p-4 text-center">
            <Upload className="mx-auto mb-2 h-6 w-6 text-[#9aa5b1]" />
            <p className="mb-1 text-[13px] font-medium text-[#081f40]">
              Drop your Excel file here, or{" "}
              <label className="cursor-pointer text-[#1faa73] hover:underline">
                browse
                <input
                  ref={fileInputRef}
                  type="file"
                  className="hidden"
                  accept=".xlsx,.csv,.tsv"
                  onChange={handleFileInput}
                  disabled={uploading}
                />
              </label>
            </p>
            <p className="text-[12px] text-[#526279]">Supports Excel (.xlsx), CSV, and TSV files</p>
            {uploading && (
              <div className="mt-4 space-y-2">
                <div className="flex items-center justify-between text-[13px]">
                  <span className="text-[#526279]">Uploading...</span>
                  <span className="font-medium text-[#1faa73]">{uploadProgress}%</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-2">
                  <div 
                    className="h-2 rounded-full bg-[#1faa73] transition-all duration-300 ease-out"
                    style={{ width: `${uploadProgress}%` }}
                  />
                </div>
              </div>
            )}
          </div>
        ) : (
          <div className="rounded-[10px] border border-[rgba(8,31,64,0.04)] bg-[#fafbfb] px-[14px] py-[16px]">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-[#1faa73]" />
                <div>
                  <p className="text-[13px] font-medium text-[#081f40]">{file.name}</p>
                  <p className="text-[11px] text-[#526279]">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                  {uploading && (
                    <div className="flex items-center gap-1 mt-1">
                      <div className="h-3 w-3 animate-spin rounded-full border-b-2 border-[#1faa73]"></div>
                      <p className="text-[11px] text-[#1faa73]">Uploading...</p>
                    </div>
                  )}
                  {uploadedFileId && !uploading && (
                    <p className="text-[11px] text-[#1faa73]">Uploaded successfully</p>
                  )}
                </div>
              </div>
              <Button 
                variant="ghost" 
                size="icon" 
                onClick={handleRemoveFile} 
                className="h-6 w-6 rounded-full text-[#526279] hover:bg-white"
                disabled={uploading}
              >
                <X className="w-3 h-3" />
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
