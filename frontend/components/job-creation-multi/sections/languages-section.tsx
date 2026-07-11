"use client";

import { useState } from "react";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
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
import { Check, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { useMultiFileJob } from "../multi-file-context";
import { SectionShell } from "./section-shell";

interface Language {
  id: number | string;
  name: string;
  code: string;
}

export function LanguagesSection() {
  const {
    project,
    activeTab,
    updateActiveForm,
    getWizardBootstrapSection,
    isWizardBootstrapLoading,
  } = useMultiFileJob();
  const [sourceOpen, setSourceOpen] = useState(false);
  const [targetOpen, setTargetOpen] = useState(false);

  const sourceResponse = getWizardBootstrapSection<{
    source_languages?: Language[];
  }>("project_source_languages");
  const targetResponse = getWizardBootstrapSection<{
    target_languages?: Language[];
  }>("project_target_languages");
  const sourceLanguages =
    sourceResponse?.source_languages ?? project.source_languages ?? [];
  const targetLanguages =
    targetResponse?.target_languages ?? project.target_languages ?? [];
  const loading =
    isWizardBootstrapLoading &&
    (!sourceResponse?.source_languages || !targetResponse?.target_languages);

  if (!activeTab) return null;

  const sourceValue = activeTab.formData.sourceLanguage;
  const targetValue = Array.isArray(activeTab.formData.targetLanguage)
    ? activeTab.formData.targetLanguage[0]
    : activeTab.formData.targetLanguage;

  return (
    <SectionShell title="Source & target languages" helper="Select source and target languages">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="space-y-2">
          <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
            Source language*
          </Label>
          <Popover open={sourceOpen} onOpenChange={setSourceOpen}>
            <PopoverTrigger asChild>
              <Button
                variant="outline"
                role="combobox"
                disabled={loading}
                className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] font-normal text-[#081f40] hover:bg-white focus:border-[#1faa73] focus:ring-[#1faa73]"
              >
                <span className={sourceValue ? "text-[#081f40]" : "text-[#818d9d]"}>
                  {sourceValue
                    ? sourceLanguages.find((l) => String(l.id) === String(sourceValue))?.name ||
                      "Select"
                    : loading
                      ? "Loading..."
                      : "Select"}
                </span>
                <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-[var(--radix-popover-trigger-width)] p-0" style={{ zIndex: 9999 }}>
              <Command>
                <CommandList className="max-h-[300px] overflow-y-auto">
                  <CommandEmpty>No language found.</CommandEmpty>
                  <CommandGroup>
                    {sourceLanguages.map((lang) => (
                      <CommandItem
                        key={lang.id}
                        value={lang.name}
                        disabled={String(lang.id) === String(targetValue ?? "")}
                        onSelect={() => {
                          updateActiveForm({ sourceLanguage: String(lang.id) });
                          setSourceOpen(false);
                        }}
                      >
                        <Check
                          className={cn(
                            "mr-2 h-4 w-4",
                            String(sourceValue) === String(lang.id) ? "opacity-100" : "opacity-0",
                          )}
                        />
                        <div className="flex items-center gap-2">
                          <span className="rounded-full bg-gray-200 px-2 py-1 font-mono text-xs text-gray-700">
                            {lang.code.toUpperCase()}
                          </span>
                          {lang.name}
                        </div>
                      </CommandItem>
                    ))}
                  </CommandGroup>
                </CommandList>
              </Command>
            </PopoverContent>
          </Popover>
        </div>

        <div className="space-y-2">
          <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
            Target language*
          </Label>
          <Popover open={targetOpen} onOpenChange={setTargetOpen}>
            <PopoverTrigger asChild>
              <Button
                variant="outline"
                role="combobox"
                disabled={loading}
                className="h-9 w-full justify-between rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] font-normal text-[#081f40] hover:bg-white focus:border-[#1faa73] focus:ring-[#1faa73]"
              >
                <span className={targetValue ? "text-[#081f40]" : "text-[#818d9d]"}>
                  {targetValue
                    ? targetLanguages.find((l) => String(l.id) === String(targetValue))?.name ||
                      "Select"
                    : loading
                      ? "Loading..."
                      : "Select"}
                </span>
                <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
              </Button>
            </PopoverTrigger>
            <PopoverContent className="w-[var(--radix-popover-trigger-width)] p-0" style={{ zIndex: 9999 }}>
              <Command>
                <CommandInput placeholder="Search target language..." className="h-9" />
                <CommandList className="max-h-[300px] overflow-y-auto">
                  <CommandEmpty>No language found.</CommandEmpty>
                  <CommandGroup>
                    {targetLanguages.map((lang) => (
                      <CommandItem
                        key={lang.id}
                        value={lang.name}
                        disabled={String(lang.id) === String(sourceValue ?? "")}
                        onSelect={() => {
                          updateActiveForm({ targetLanguage: [lang.id] });
                          setTargetOpen(false);
                        }}
                      >
                        <Check
                          className={cn(
                            "mr-2 h-4 w-4",
                            String(targetValue) === String(lang.id) ? "opacity-100" : "opacity-0",
                          )}
                        />
                        <div className="flex items-center gap-2">
                          <span className="rounded-full bg-gray-200 px-2 py-1 font-mono text-xs text-gray-700">
                            {lang.code.toUpperCase()}
                          </span>
                          {lang.name}
                        </div>
                      </CommandItem>
                    ))}
                  </CommandGroup>
                </CommandList>
              </Command>
            </PopoverContent>
          </Popover>
        </div>
      </div>
    </SectionShell>
  );
}
