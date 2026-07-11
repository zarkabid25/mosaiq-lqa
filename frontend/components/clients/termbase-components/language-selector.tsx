"use client";

import React from "react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { Check, ChevronsUpDown, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

type Language = {
  id: number;
  name: string;
  code?: string;
};

type LanguageSelectorProps = {
  label: string;
  type: "source" | "target";
  selectedId?: number;
  languages: Language[];
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onSelect: (id: number) => void;
  searchValue: string;
  onSearchChange: (value: string) => void;
  scrollRef: React.RefObject<HTMLDivElement | null>;
  onScroll: (e: React.UIEvent<HTMLDivElement>) => void;
  disabledIds?: number[];
  isSearching?: boolean;
  isLoadingMore?: boolean;
  hasMore?: boolean;
  error?: string | null;
};

export function LanguageSelector({
  label,
  type,
  selectedId,
  languages,
  open,
  onOpenChange,
  onSelect,
  searchValue,
  onSearchChange,
  scrollRef,
  onScroll,
  disabledIds = [],
  isSearching = false,
  isLoadingMore = false,
  hasMore = false,
  error = null,
}: LanguageSelectorProps) {
  const selectedLanguage = languages.find((l) => l.id === selectedId);
  const selectedLabel = selectedLanguage
    ? `${selectedLanguage.code?.toUpperCase() || ""}${selectedLanguage.code ? " \u2013 " : ""}${selectedLanguage.name}`
    : null;

  return (
    <div className="space-y-[6px]">
      <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
        {label}
      </Label>
      <Popover open={open} onOpenChange={onOpenChange}>
        <PopoverTrigger asChild>
          <Button
            variant="outline"
            role="combobox"
            aria-expanded={open}
            className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-[#fafbfb] px-[10px] py-2 text-[13px] font-normal text-[#081f40] hover:bg-[#fafbfb] hover:text-[#081f40]"
          >
            {selectedLabel
              ? selectedLabel
              : error
                ? error
                : "Select"}
            <ChevronsUpDown className="ml-2 h-[14px] w-[14px] shrink-0 text-[#526279] opacity-100" />
          </Button>
        </PopoverTrigger>
        <PopoverContent
          className="w-[var(--radix-popover-trigger-width)] rounded-[10px] border border-[#ececee] p-0 shadow-[0px_12px_30px_rgba(8,31,64,0.08)]"
          style={{ zIndex: 9999 }}
          onWheel={(e) => e.stopPropagation()}
        >
          <Command shouldFilter={false}>
            <CommandInput
              placeholder={`Search ${type} language...`}
              className="h-9 text-[13px]"
              value={searchValue}
              onValueChange={onSearchChange}
            />
            <CommandList
              ref={scrollRef}
              className="max-h-[300px] overflow-y-auto"
              onScroll={onScroll}
            >
              <CommandEmpty>
                {isSearching ? "Searching..." : "No language found."}
              </CommandEmpty>
              <CommandGroup>
                {languages.map((lang) => (
                  <CommandItem
                    key={lang.id}
                    value={lang.name}
                    onSelect={() => {
                      onSelect(lang.id);
                      onOpenChange(false);
                    }}
                    disabled={disabledIds.includes(lang.id)}
                  >
                    <Check
                      className={cn(
                        "mr-2 h-4 w-4",
                        selectedId === lang.id ? "opacity-100" : "opacity-0"
                      )}
                    />
                    <div className="flex items-center gap-2">
                      <span className="rounded-full bg-[#eef2f6] px-2 py-1 font-mono text-[10px] text-[#526279]">
                        {lang.code?.toUpperCase()}
                      </span>
                      {lang.name}
                    </div>
                  </CommandItem>
                ))}
                {isLoadingMore && hasMore && (
                  <div className="flex items-center justify-center p-2">
                    <Loader2 className="h-4 w-4 animate-spin text-gray-500" />
                    <span className="ml-2 text-sm text-gray-500">
                      Loading more...
                    </span>
                  </div>
                )}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </div>
  );
}
