"use client";

import { useEffect, useState } from "react";
import { cn } from "@/lib/utils";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Slider } from "@/components/ui/slider";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useMultiFileJob } from "../multi-file-context";
import { SectionShell } from "./section-shell";
import { shouldShowColumnMappingFields } from "@/lib/tabular-file";

type SegmentMode = "row_range" | "percentage" | "word_count";

export function ColumnMappingSection() {
  const { activeTab, updateActiveForm } = useMultiFileJob();
  if (!activeTab) return null;

  const totalSegments = activeTab.fileUpload?.total_rows ?? 0;
  const totalWords = activeTab.fileUpload?.total_words ?? 0;
  const fd = activeTab.formData;
  const fileName = activeTab.fileUpload?.original_name ?? activeTab.originalFile?.name;
  const needsColumnMapping = shouldShowColumnMappingFields(fileName);
  const headers = activeTab.fileUpload?.headers ?? [];

  return (
    <SectionShell title="Job name">
      <div className="space-y-2">
        <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
          Job name*
        </Label>
        <Input
          value={fd.jobName}
          onChange={(e) => updateActiveForm({ jobName: e.target.value })}
          placeholder="Enter job name"
          className="h-9 rounded-[8px] border-[#ececee] bg-white text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus-visible:border-[#1faa73] focus-visible:ring-[#1faa73]"
        />
      </div>

      {needsColumnMapping && headers.length > 0 && (
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-2">
            <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
              Source column*
            </Label>
            <Select
              value={fd.sourceColumn}
              onValueChange={(value) => updateActiveForm({ sourceColumn: value })}
            >
              <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white text-[13px] text-[#081f40] focus:border-[#1faa73] focus:ring-[#1faa73]">
                <SelectValue placeholder="Select source column" />
              </SelectTrigger>
              <SelectContent>
                {headers.map((h) => (
                  <SelectItem key={h} value={h}>{h}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
              Target column*
            </Label>
            <Select
              value={fd.targetColumn}
              onValueChange={(value) => updateActiveForm({ targetColumn: value })}
            >
              <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white text-[13px] text-[#081f40] focus:border-[#1faa73] focus:ring-[#1faa73]">
                <SelectValue placeholder="Select target column" />
              </SelectTrigger>
              <SelectContent>
                {headers.map((h) => (
                  <SelectItem key={h} value={h}>{h}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>
      )}

      <SegmentSelectionControls
        tabId={activeTab.id}
        qaEnabled={fd.qaEnabled}
        segmentSelectionMode={fd.segmentSelectionMode as SegmentMode}
        lowerSegmentRange={fd.lowerSegmentRange}
        upperSegmentRange={fd.upperSegmentRange}
        percentageValue={fd.percentageValue}
        numberOfWordsValue={fd.numberOfWordsValue}
        totalSegments={totalSegments}
        totalWords={totalWords}
        onQaEnabledChange={(val) =>
          updateActiveForm({ qaEnabled: val, segmentRangeError: null })
        }
        onModeChange={(mode) =>
          updateActiveForm({
            segmentSelectionMode: mode,
            percentageValue:
              mode === "percentage" ? fd.percentageValue ?? 25 : fd.percentageValue,
            segmentRangeError: null,
          })
        }
        onFieldChange={(patch) => updateActiveForm(patch)}
      />
    </SectionShell>
  );
}

interface SegmentSelectionControlsProps {
  tabId: string;
  qaEnabled: boolean;
  segmentSelectionMode: SegmentMode;
  lowerSegmentRange?: string | number;
  upperSegmentRange?: string | number;
  percentageValue?: string | number;
  numberOfWordsValue?: string | number;
  totalSegments: number;
  totalWords: number;
  onQaEnabledChange: (val: boolean) => void;
  onModeChange: (mode: SegmentMode) => void;
  onFieldChange: (patch: {
    lowerSegmentRange?: string | number;
    upperSegmentRange?: string | number;
    percentageValue?: string | number;
    numberOfWordsValue?: string | number;
    segmentRangeError?: string | null;
  }) => void;
}

function SegmentSelectionControls({
  tabId,
  qaEnabled,
  segmentSelectionMode,
  lowerSegmentRange,
  upperSegmentRange,
  percentageValue,
  numberOfWordsValue,
  totalSegments,
  totalWords,
  onQaEnabledChange,
  onModeChange,
  onFieldChange,
}: SegmentSelectionControlsProps) {
  const [lowerLocal, setLowerLocal] = useState<string | number | undefined>(lowerSegmentRange);
  const [upperLocal, setUpperLocal] = useState<string | number | undefined>(upperSegmentRange);
  const [percentageLocal, setPercentageLocal] = useState<string | number | undefined>(percentageValue);
  const [wordsLocal, setWordsLocal] = useState<string | number | undefined>(numberOfWordsValue);

  const [lowerError, setLowerError] = useState<string | null>(null);
  const [upperError, setUpperError] = useState<string | null>(null);
  const [percentageError, setPercentageError] = useState<string | null>(null);
  const [wordsError, setWordsError] = useState<string | null>(null);

  useEffect(() => setLowerLocal(lowerSegmentRange), [lowerSegmentRange]);
  useEffect(() => setUpperLocal(upperSegmentRange), [upperSegmentRange]);
  useEffect(() => setPercentageLocal(percentageValue), [percentageValue]);
  useEffect(() => setWordsLocal(numberOfWordsValue), [numberOfWordsValue]);

  // Re-validate the word count bound when totalWords becomes available
  // (e.g. the file is still being parsed when the user picked a value).
  useEffect(() => {
    if (wordsLocal === undefined || wordsLocal === "") {
      setWordsError(null);
      return;
    }
    const n = typeof wordsLocal === "number" ? wordsLocal : parseInt(String(wordsLocal), 10);
    if (Number.isNaN(n) || n < 1) {
      setWordsError(
        totalWords > 0
          ? `Value must be between 1 and ${totalWords}`
          : "Enter a valid integer ≥ 1",
      );
    } else if (totalWords > 0 && n > totalWords) {
      setWordsError(`Value must be between 1 and ${totalWords}`);
    } else {
      setWordsError(null);
    }
  }, [totalWords, wordsLocal]);

  const filterSummaryLabel = qaEnabled
    ? totalSegments > 0
      ? `All Segments (${totalSegments} total)`
      : "All Segments (segments will be available after file upload)"
    : segmentSelectionMode === "percentage"
      ? "Percentage"
      : segmentSelectionMode === "word_count"
        ? totalWords > 0
          ? `Number of Words (${totalWords} total)`
          : "Number of Words"
        : totalSegments > 0
          ? `Row Range (${totalSegments} total)`
          : "Row Range";

  const options: Array<{ value: SegmentMode; label: string }> = [
    { value: "row_range", label: "Row range" },
    { value: "percentage", label: "Percentage" },
    { value: "word_count", label: "Number of words" },
  ];

  return (
    <div className="mt-5 space-y-3">
      <div className="flex items-center gap-2">
        <Checkbox
          id={`qa-enabled-${tabId}`}
          checked={qaEnabled}
          onCheckedChange={(checked) => onQaEnabledChange(Boolean(checked))}
          className="rounded-[4px] border-[#d7dde5] text-white shadow-none data-[state=checked]:border-[#081f40] data-[state=checked]:bg-[#081f40] data-[state=checked]:shadow-[0px_1px_2px_0px_rgba(0,0,0,0.1)] focus-visible:ring-[#081f40]"
        />
        <Label
          htmlFor={`qa-enabled-${tabId}`}
          className="cursor-pointer text-[13px] font-medium text-[#526279]"
        >
          {filterSummaryLabel}
        </Label>
      </div>

      {!qaEnabled && (
        <div className="rounded-[10px] border border-[#f0f2f4] bg-white p-4">
          <div className="space-y-2">
            <h4 className="text-[13px] font-medium text-[#081f40]">Segment Selection</h4>
            <p className="text-[13px] text-[rgba(82,98,121,0.7)]">
              Choose how you want to limit processing when all segments are not selected.
            </p>
          </div>

          <div
            role="radiogroup"
            aria-label="Segment selection mode"
            className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3"
          >
            {options.map((option) => {
              const isSelected = segmentSelectionMode === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={isSelected}
                  onClick={() => {
                    setLowerError(null);
                    setUpperError(null);
                    setPercentageError(null);
                    setWordsError(null);
                    onModeChange(option.value);
                  }}
                  className={cn(
                    "flex h-9 items-center gap-2 rounded-[8px] border bg-[#fafbfb] px-[10px] py-2 text-left text-[13px] font-normal text-[#081f40] transition-colors",
                    isSelected
                      ? "border-[#1faa73] bg-[rgba(31,170,115,0.06)]"
                      : "border-[#ececee] hover:bg-[#f5f8f6]",
                  )}
                >
                  <span
                    aria-hidden="true"
                    className={cn(
                      "relative inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-[4px] border bg-white",
                      isSelected ? "border-[#667085]" : "border-[#98A2B3]",
                    )}
                  >
                    {isSelected ? (
                      <span className="h-[6px] w-[6px] rounded-[1px] bg-[#667085]" />
                    ) : null}
                  </span>
                  <span>{option.label}</span>
                </button>
              );
            })}
          </div>

          {segmentSelectionMode === "row_range" && (
            <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="space-y-1">
                <Label
                  htmlFor={`lowerSegment-${tabId}`}
                  className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
                >
                  Lower segment
                </Label>
                <Input
                  id={`lowerSegment-${tabId}`}
                  type="number"
                  min={1}
                  max={totalSegments || undefined}
                  placeholder="e.g., 1"
                  value={String(lowerLocal ?? "")}
                  onChange={(e) => {
                    const raw = e.target.value;
                    setLowerLocal(raw);
                    if (!raw) {
                      setLowerError(null);
                      onFieldChange({ lowerSegmentRange: 0, segmentRangeError: null });
                      return;
                    }
                    const n = parseInt(raw, 10);
                    if (Number.isNaN(n) || n < 1) {
                      const msg = "Enter a valid integer ≥ 1";
                      setLowerError(msg);
                      onFieldChange({ lowerSegmentRange: raw, segmentRangeError: msg });
                      return;
                    }
                    if (totalSegments && n > totalSegments) {
                      const msg = `Value must be between 1 and ${totalSegments}`;
                      setLowerError(msg);
                      onFieldChange({ lowerSegmentRange: n, segmentRangeError: msg });
                      return;
                    }
                    const upperVal = upperLocal ? parseInt(String(upperLocal), 10) : null;
                    if (upperVal && n > upperVal) {
                      const msg = "Lower cannot be greater than Upper";
                      setLowerError(msg);
                      onFieldChange({ lowerSegmentRange: n, segmentRangeError: msg });
                      return;
                    }
                    setLowerError(null);
                    onFieldChange({
                      lowerSegmentRange: n,
                      segmentRangeError: upperError || null,
                    });
                  }}
                  className={cn(
                    "h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus:border-[#1faa73] focus:ring-[#1faa73]",
                    lowerError ? "border-red-400" : "",
                  )}
                  aria-label="Lower segment range"
                />
                {lowerError && <p className="mt-1 text-xs text-red-600">{lowerError}</p>}
              </div>

              <div className="space-y-1">
                <Label
                  htmlFor={`upperSegment-${tabId}`}
                  className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
                >
                  Upper segment
                </Label>
                <Input
                  id={`upperSegment-${tabId}`}
                  type="number"
                  min={1}
                  max={totalSegments || undefined}
                  placeholder="e.g., 100"
                  value={String(upperLocal ?? "")}
                  onChange={(e) => {
                    const raw = e.target.value;
                    setUpperLocal(raw);
                    if (!raw) {
                      setUpperError(null);
                      onFieldChange({ upperSegmentRange: 0, segmentRangeError: null });
                      return;
                    }
                    const n = parseInt(raw, 10);
                    if (Number.isNaN(n) || n < 1) {
                      const msg = "Enter a valid integer ≥ 1";
                      setUpperError(msg);
                      onFieldChange({ upperSegmentRange: raw, segmentRangeError: msg });
                      return;
                    }
                    if (totalSegments && n > totalSegments) {
                      const msg = `Value must be between 1 and ${totalSegments}`;
                      setUpperError(msg);
                      onFieldChange({ upperSegmentRange: n, segmentRangeError: msg });
                      return;
                    }
                    const lowerVal = lowerLocal ? parseInt(String(lowerLocal), 10) : null;
                    if (lowerVal && n < lowerVal) {
                      const msg = "Upper cannot be less than Lower";
                      setUpperError(msg);
                      onFieldChange({ upperSegmentRange: n, segmentRangeError: msg });
                      return;
                    }
                    setUpperError(null);
                    onFieldChange({
                      upperSegmentRange: n,
                      segmentRangeError: lowerError || null,
                    });
                  }}
                  className={cn(
                    "h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus:border-[#1faa73] focus:ring-[#1faa73]",
                    upperError ? "border-red-400" : "",
                  )}
                  aria-label="Upper segment range"
                />
                {upperError && <p className="mt-1 text-xs text-red-600">{upperError}</p>}
              </div>
            </div>
          )}

          {segmentSelectionMode === "percentage" && (
            <div className="mt-4 rounded-[8px] border border-[#eef2f6] bg-[#fbfcfd] p-4">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">
                    Percentage
                  </Label>
                  <p className="mt-1 text-[12px] text-[rgba(82,98,121,0.7)]">
                    Process the first percentage of segments from the file.
                  </p>
                </div>
                <span className="min-w-[56px] text-right text-[13px] font-medium text-[#081f40]">
                  {Number(percentageLocal || 25).toFixed(1).replace(/\.0$/, "")}%
                </span>
              </div>
              <div className="mt-4">
                <Slider
                  value={[Number(percentageLocal || 25)]}
                  min={0.1}
                  max={100}
                  step={0.1}
                  className="[&_[data-slot=slider-track]]:bg-[#dff3e8] [&_[data-slot=slider-range]]:bg-[#1faa73] [&_[data-slot=slider-thumb]]:border-[#1faa73] [&_[data-slot=slider-thumb]]:bg-white [&_[data-slot=slider-thumb]]:shadow-[0_0_0_3px_rgba(31,170,115,0.12)]"
                  onValueChange={(value) => {
                    const next = Number((value[0] ?? 25).toFixed(1));
                    setPercentageLocal(next);
                    setPercentageError(null);
                    onFieldChange({
                      percentageValue: next,
                      segmentRangeError: null,
                    });
                  }}
                  aria-label="Percentage segment selection"
                />
              </div>
              {percentageError && (
                <p className="mt-2 text-xs text-red-600">{percentageError}</p>
              )}
            </div>
          )}

          {segmentSelectionMode === "word_count" && (
            <div className="mt-4 space-y-1">
              <Label
                htmlFor={`numberOfWordsValue-${tabId}`}
                className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]"
              >
                Number of words
              </Label>
              <Input
                id={`numberOfWordsValue-${tabId}`}
                type="number"
                min={1}
                max={totalWords || undefined}
                placeholder="e.g., 5000"
                value={String(wordsLocal ?? "")}
                onChange={(e) => {
                  const raw = e.target.value;
                  setWordsLocal(raw);
                  if (!raw) {
                    setWordsError(null);
                    onFieldChange({ numberOfWordsValue: 0, segmentRangeError: null });
                    return;
                  }
                  const n = parseInt(raw, 10);
                  if (Number.isNaN(n) || n < 1) {
                    const msg =
                      totalWords > 0
                        ? `Value must be between 1 and ${totalWords}`
                        : "Enter a valid integer ≥ 1";
                    setWordsError(msg);
                    onFieldChange({ numberOfWordsValue: raw, segmentRangeError: msg });
                    return;
                  }
                  if (totalWords && n > totalWords) {
                    const msg = `Value must be between 1 and ${totalWords}`;
                    setWordsError(msg);
                    onFieldChange({ numberOfWordsValue: n, segmentRangeError: msg });
                    return;
                  }
                  setWordsError(null);
                  onFieldChange({ numberOfWordsValue: n, segmentRangeError: null });
                }}
                className={cn(
                  "h-9 rounded-[6px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] placeholder:text-[#818d9d] focus:border-[#1faa73] focus:ring-[#1faa73]",
                  wordsError ? "border-red-400" : "",
                )}
                aria-label="Number of words selection"
              />
              {wordsError && <p className="mt-1 text-xs text-red-600">{wordsError}</p>}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
