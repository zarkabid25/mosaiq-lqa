"use client";

import React from "react";
import { X } from "lucide-react";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { getUniqueStrings } from "@/lib/tabular-file";

type ColumnMappingProps = {
  availableColumns: string[];
  selectedSrcHeader: string;
  selectedTrgHeader: string;
  onSrcHeaderChange: (value: string) => void;
  onTrgHeaderChange: (value: string) => void;
};

export function ColumnMapping({
  availableColumns,
  selectedSrcHeader,
  selectedTrgHeader,
  onSrcHeaderChange,
  onTrgHeaderChange,
}: ColumnMappingProps) {
  const uniqueColumns = React.useMemo(
    () =>
      getUniqueStrings(availableColumns).filter(
        (c) => c.trim().toLowerCase() !== "id",
      ),
    [availableColumns]
  );

  return (
    <div className="space-y-[10px]">
      <Label className="text-[13px] font-semibold text-[#081f40]">
        Column mapping
      </Label>
      <p className="mb-1 text-[12px] text-[#526279]">
        Select which columns contain the source and target terms from your
        uploaded file.
      </p>
      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
        <div className="space-y-[6px]">
          <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
            Source Column *
          </Label>
          <div className="relative">
            <Select value={selectedSrcHeader} onValueChange={onSrcHeaderChange}>
              <SelectTrigger
                className={`h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40] ${
                  selectedSrcHeader ? "pr-12" : ""
                }`}
              >
                <SelectValue placeholder="Select" />
              </SelectTrigger>
              <SelectContent className="rounded-[10px] border border-[#ececee] shadow-[0px_12px_30px_rgba(8,31,64,0.08)]">
                {uniqueColumns
                  .filter((column) => column !== selectedTrgHeader)
                  .map((column) => (
                    <SelectItem key={column} value={column}>
                      {column}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
            {selectedSrcHeader && (
              <button
                type="button"
                onClick={() => onSrcHeaderChange("")}
                aria-label="Clear source column"
                className="absolute right-7 top-1/2 -translate-y-1/2 rounded p-0.5 text-[#526279] transition-colors hover:bg-[#eef2f6] hover:text-[#081f40]"
              >
                <X className="h-[14px] w-[14px]" />
              </button>
            )}
          </div>
        </div>

        <div className="space-y-[6px]">
          <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
            Target Column *
          </Label>
          <div className="relative">
            <Select value={selectedTrgHeader} onValueChange={onTrgHeaderChange}>
              <SelectTrigger
                className={`h-9 rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] text-[13px] text-[#081f40] ${
                  selectedTrgHeader ? "pr-12" : ""
                }`}
              >
                <SelectValue placeholder="Select" />
              </SelectTrigger>
              <SelectContent className="rounded-[10px] border border-[#ececee] shadow-[0px_12px_30px_rgba(8,31,64,0.08)]">
                {uniqueColumns
                  .filter((column) => column !== selectedSrcHeader)
                  .map((column) => (
                    <SelectItem key={column} value={column}>
                      {column}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
            {selectedTrgHeader && (
              <button
                type="button"
                onClick={() => onTrgHeaderChange("")}
                aria-label="Clear target column"
                className="absolute right-7 top-1/2 -translate-y-1/2 rounded p-0.5 text-[#526279] transition-colors hover:bg-[#eef2f6] hover:text-[#081f40]"
              >
                <X className="h-[14px] w-[14px]" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
