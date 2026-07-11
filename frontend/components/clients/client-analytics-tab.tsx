"use client";

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import {
  CalendarDays,
  Check,
  ChevronDown,
  Maximize2,
  Search,
  SendHorizontal,
  X,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";
import {
  Command,
  CommandEmpty,
  CommandGroup,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Pagination,
  PaginationContent,
  PaginationFirst,
  PaginationItem,
  PaginationLast,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
} from "@/components/ui/pagination";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "@/lib/toast";
import { useDebouncedValue } from "@/hooks/use-debounced-value";
import {
  getClientAnalyticsFilters,
  getClientAnalyticsErrorBreakdown,
  getClientAnalyticsInsights,
  getClientAnalyticsJobsEfficiency,
  getClientAnalyticsQualityTrend,
  getClientAnalyticsRiskMatrix,
  getClientAnalyticsSummary,
  type AnalyticsFilterGranularity,
  type AnalyticsFilterLanguage,
  type AnalyticsFilterLinguist,
  type AnalyticsFilterProject,
  type AnalyticsFilterWorkflow,
  type AnalyticsGranularity,
  type AnalyticsPagination,
  type ErrorBreakdownItem,
  type JobsEfficiencyItem,
  type RiskMatrixResponse,
} from "@/services/clientAnalyticsService";

type AnalyticsStatCard = {
  label: string;
  value: string;
  secondary: string;
  trend?: "up" | "down";
};

type SummaryFragment = {
  text: string;
  strong?: boolean;
};

type JobMetric = {
  value: number;
  delta: number;
  positiveWhen: "high" | "low";
};

type JobsEfficiencyRow = {
  id: number;
  job: string;
  score: number;
  aiPrecision: JobMetric;
  transPushback: JobMetric;
  reviewerHold: JobMetric;
  arbitration: JobMetric;
};

type FilterState = {
  date_from: string;
  date_to: string;
  granularity: AnalyticsGranularity;
  project_ids: number[];
  source_language_ids: number[];
  target_language_ids: number[];
  linguist_ids: number[];
  workflow?: string;
};

type FilterOption = {
  value: string;
  label: string;
};

const assistantSuggestions = [
  "Analyze quality drop in German this week",
  "Show highest risk language pairs",
  "Why is reviewer hold increasing in DE?",
  "Summarize terminology error",
] as const;

const assistantReply =
  "Hi John! German quality decreased by 2.1% in Week 4, primarily driven by an increase in terminology inconsistencies, which rose by 18% compared to the previous week. Additionally, reviewer hold rate reached 52%, indicating elevated friction during the validation stage. This suggests that quality decline is more workflow-driven than AI precision-related.";

type AssistantMode = "closed" | "welcome" | "typing" | "chat";

const QUALITY_SERIES_COLORS = [
  "#3473FF",
  "#26DA38",
  "#FF8A65",
  "#DF61FF",
  "#9BA4B1",
  "#14B8A6",
  "#F59E0B",
  "#8B5CF6",
] as const;

const DEFAULT_PAGE_SIZE = 10;

function getDefaultDateRange() {
  const today = new Date();
  const end = new Date(today);
  const start = new Date(today);
  start.setDate(start.getDate() - 30);

  const toDateString = (date: Date) => date.toISOString().slice(0, 10);

  return {
    date_from: toDateString(start),
    date_to: toDateString(end),
  };
}

function formatVolumeTick(value: number) {
  if (value >= 1000000) return "1M";
  if (value >= 1000) return `${Math.round(value / 1000)}K`;
  return `${value}`;
}

function formatPeriodLabel(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
  });
}

function formatPercent(value: number | null | undefined, digits = 0) {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return "0%";
  }
  return `${value.toFixed(digits)}%`;
}

function formatWords(value: number | null | undefined) {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return "0";
  }

  if (value >= 1000000) {
    return `${Number((value / 1000000).toFixed(1))}M`;
  }

  if (value >= 1000) {
    return `${Number((value / 1000).toFixed(0))}K`;
  }

  return `${value}`;
}

function toTitleCase(value: string | null | undefined) {
  if (!value) {
    return "";
  }
  return value.replace(/\b\w/g, (char) => char.toUpperCase());
}

function truncateAxisLabel(value: string, maxLength: number) {
  if (value.length <= maxLength) {
    return value;
  }

  const nextValue = value.slice(0, maxLength).trimEnd();
  const lastSpaceIndex = nextValue.lastIndexOf(" ");

  if (lastSpaceIndex > Math.floor(maxLength * 0.55)) {
    return `${nextValue.slice(0, lastSpaceIndex)}...`;
  }

  return `${nextValue}...`;
}

function getAxisLabelLines(value: string, maxCharsPerLine: number) {
  const normalizedValue = value.trim();

  if (!normalizedValue) {
    return [""];
  }

  if (normalizedValue.length <= maxCharsPerLine) {
    return [normalizedValue];
  }

  const breakIndex = normalizedValue.lastIndexOf(" ", maxCharsPerLine);

  if (breakIndex <= Math.floor(maxCharsPerLine * 0.55)) {
    return [truncateAxisLabel(normalizedValue, maxCharsPerLine)];
  }

  return [
    normalizedValue.slice(0, breakIndex).trimEnd(),
    truncateAxisLabel(normalizedValue.slice(breakIndex + 1).trimStart(), maxCharsPerLine),
  ];
}

function ErrorBreakdownXAxisTick({
  x = 0,
  y = 0,
  payload,
  expanded = false,
}: {
  x?: number;
  y?: number;
  payload?: { value?: string };
  expanded?: boolean;
}) {
  const label = String(payload?.value || "");
  const labelLines = getAxisLabelLines(label, expanded ? 14 : 11);

  return (
    <g transform={`translate(${x},${y})`}>
      <title>{label}</title>
      <text x={0} y={0} textAnchor="middle" fill="#526279" fontSize={12}>
        {labelLines.map((line, index) => (
          <tspan
            key={`${label}-${index}`}
            x={0}
            dy={index === 0 ? (labelLines.length > 1 ? 12 : 16) : 14}
          >
            {line}
          </tspan>
        ))}
      </text>
    </g>
  );
}

function getRiskCellColor(value: number) {
  // Same 4-shade green palette as the original risk matrix — higher value
  // now means better quality (darker green), brackets rescaled to quality %.
  if (value >= 90) return "#0C442E";
  if (value >= 80) return "#136645";
  if (value >= 70) return "#19885C";
  return "#35B381";
}

function FilterButton({
  icon,
  label,
  onClick,
}: {
  icon: ReactNode;
  label: string;
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="inline-flex h-9 items-center gap-2 rounded-lg border border-[#ECECEE] bg-[#FAFBFB] px-[10px] text-[13px] font-normal leading-4 tracking-[0.14px] text-[#384B65] transition-colors hover:bg-[#F4F6F8]"
    >
      <span className="flex h-4 w-4 items-center justify-center text-[#384A65]">
        {icon}
      </span>
      <span>{label}</span>
      <ChevronDown className="h-[14px] w-[14px] text-[#384A65]" strokeWidth={1.8} />
    </button>
  );
}

function GranularitySelector({
  value,
  options,
  onChange,
}: {
  value: AnalyticsGranularity;
  options: AnalyticsFilterGranularity[];
  onChange: (value: AnalyticsGranularity) => void;
}) {
  return (
    <div className="relative inline-flex">
      <select
        value={value}
        onChange={(event) => onChange(event.target.value as AnalyticsGranularity)}
        className="inline-flex h-9 appearance-none items-center gap-2 rounded-lg border border-[#ECECEE] bg-[#FAFBFB] px-[10px] pr-8 text-[13px] font-normal leading-4 tracking-[0.14px] text-[#384B65] outline-none transition-colors hover:bg-[#F4F6F8]"
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <ChevronDown
        className="pointer-events-none absolute right-[10px] top-1/2 h-[14px] w-[14px] -translate-y-1/2 text-[#384A65]"
        strokeWidth={1.8}
      />
    </div>
  );
}

function DrawerMultiSelectSection({
  placeholder,
  options,
  selectedValues,
  onChange,
  emptyText = "No options found.",
}: {
  placeholder: string;
  options: FilterOption[];
  selectedValues: string[];
  onChange: (values: string[]) => void;
  emptyText?: string;
}) {
  const [open, setOpen] = useState(false);

  const selectedOptions = options.filter((option) => selectedValues.includes(option.value));

  const handleToggle = (value: string) => {
    onChange(
      selectedValues.includes(value)
        ? selectedValues.filter((item) => item !== value)
        : [...selectedValues, value]
    );
  };

  const handleRemove = (value: string) => {
    onChange(selectedValues.filter((item) => item !== value));
  };

  return (
    <>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button
            type="button"
            className="flex h-9 w-full items-center justify-between rounded-lg border border-[#ECECEE] bg-[#FAFBFB] px-[10px] text-left text-[13px] outline-none"
          >
            <span className={selectedOptions.length > 0 ? "text-[#081F40]" : "text-[#818D9D]"}>
              {placeholder}
            </span>
            <ChevronDown className="h-[14px] w-[14px] text-[#081F40]" strokeWidth={1.8} />
          </button>
        </PopoverTrigger>
        <PopoverContent
          align="start"
          className="w-[var(--radix-popover-trigger-width)] rounded-[8px] border border-[#ECECEE] bg-white p-0 shadow-[0px_4px_10px_0px_rgba(0,0,0,0.03),0px_18px_18px_0px_rgba(0,0,0,0.03),0px_40px_24px_0px_rgba(0,0,0,0.02),0px_71px_28px_0px_rgba(0,0,0,0.01),0px_111px_31px_0px_rgba(0,0,0,0)]"
          style={{ zIndex: 9999 }}
        >
          <Command shouldFilter={false} className="rounded-[8px] bg-white">
            <CommandList className="max-h-[180px] overflow-y-auto">
              <CommandEmpty className="py-8 text-center text-[13px] text-[rgba(8,31,64,0.8)]">
                {emptyText}
              </CommandEmpty>
              <CommandGroup className="p-1">
                {options.map((option) => {
                  const isSelected = selectedValues.includes(option.value);
                  return (
                    <CommandItem
                      key={option.value}
                      value={option.value}
                      onSelect={() => handleToggle(option.value)}
                      className="flex h-[34px] cursor-pointer items-center justify-between gap-2 rounded-none px-3 py-0 text-[13px] text-[rgba(8,31,64,0.8)] aria-selected:bg-transparent data-[selected=true]:bg-transparent"
                    >
                      <span>{option.label}</span>
                      {isSelected ? (
                        <Check className="h-4 w-4 text-[#1FAA73]" strokeWidth={2} />
                      ) : null}
                    </CommandItem>
                  );
                })}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>

      {selectedOptions.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {selectedOptions.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => handleRemove(option.value)}
              className="inline-flex h-10 items-center gap-2 rounded-full bg-[#0AA57A] px-4 text-[13px] font-medium text-white"
            >
              <span>{option.label}</span>
              <X className="h-4 w-4" strokeWidth={2} />
            </button>
          ))}
        </div>
      ) : null}
    </>
  );
}

function FiltersDrawer({
  open,
  onOpenChange,
  draftFilters,
  onDraftChange,
  onApply,
  onReset,
  projects,
  sourceLanguages,
  targetLanguages,
  linguists,
  workflows,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  draftFilters: FilterState;
  onDraftChange: (filters: FilterState) => void;
  onApply: () => void;
  onReset: () => void;
  projects: AnalyticsFilterProject[];
  sourceLanguages: AnalyticsFilterLanguage[];
  targetLanguages: AnalyticsFilterLanguage[];
  linguists: AnalyticsFilterLinguist[];
  workflows: AnalyticsFilterWorkflow[];
}) {
  const projectOptions: FilterOption[] = projects.map((project) => ({
    value: String(project.id),
    label: project.project_name,
  }));

  const sourceLanguageOptions: FilterOption[] = sourceLanguages.map((language) => ({
    value: String(language.id),
    label: `${language.name}${language.code ? ` - ${language.code.toUpperCase()}` : ""}`,
  }));

  const targetLanguageOptions: FilterOption[] = targetLanguages.map((language) => ({
    value: String(language.id),
    label: `${language.name}${language.code ? ` - ${language.code.toUpperCase()}` : ""}`,
  }));

  const linguistOptions: FilterOption[] = linguists.map((linguist) => ({
    value: String(linguist.id),
    label: linguist.name || linguist.email,
  }));

  const workflowOptions: FilterOption[] = workflows;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        hideClose
        overlayClassName="bg-[rgba(8,31,64,0.24)]"
        className="!left-auto !right-0 !top-0 !translate-x-0 !translate-y-0 flex h-[100dvh] w-full max-w-none rounded-none rounded-l-[4px] border-l border-[#F0F2F4] bg-white p-0 shadow-[0_20px_60px_rgba(8,31,64,0.14)] sm:w-[400px]"
      >
        <div className="flex h-full w-full flex-col">
          <div className="flex h-[52px] items-center justify-between border-b border-[#F0F2F4] px-5 py-4">
            <DialogTitle className="text-[16px] font-semibold leading-[19px] text-[#081F40]">
              Filters
            </DialogTitle>
            <button
              type="button"
              onClick={() => onOpenChange(false)}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[rgba(8,31,64,0.7)] transition-colors hover:bg-[rgba(8,31,64,0.04)] hover:text-[#081F40]"
              aria-label="Close filters"
            >
              <X className="h-5 w-5" strokeWidth={1.8} />
            </button>
          </div>

          <div className="flex min-h-0 flex-1 flex-col overflow-y-auto px-5 py-4">
            <div className="flex flex-col gap-4">
              <section className="box-border flex flex-col gap-2 rounded-lg border border-[#ECECEE] p-[10px]">
                <span className="px-0.5 text-[12px] font-medium leading-[15px] tracking-[0.14px] text-[#526279]">
                  Project
                </span>
                <DrawerMultiSelectSection
                  placeholder="Select"
                  options={projectOptions}
                  selectedValues={draftFilters.project_ids.map(String)}
                  onChange={(values) =>
                    onDraftChange({
                      ...draftFilters,
                      project_ids: values.map(Number),
                    })
                  }
                  emptyText="No projects found."
                />
              </section>

              <section className="box-border flex flex-col gap-2 rounded-lg border border-[#ECECEE] p-[10px]">
                <span className="px-0.5 text-[12px] font-medium leading-[15px] tracking-[0.14px] text-[#526279]">
                  Source language
                </span>
                <DrawerMultiSelectSection
                  placeholder="Select"
                  options={sourceLanguageOptions}
                  selectedValues={draftFilters.source_language_ids.map(String)}
                  onChange={(values) =>
                    onDraftChange({
                      ...draftFilters,
                      source_language_ids: values.map(Number),
                    })
                  }
                  emptyText="No source languages found."
                />
              </section>

              <section className="box-border flex flex-col gap-2 rounded-lg border border-[#ECECEE] p-[10px]">
                <span className="px-0.5 text-[12px] font-medium leading-[15px] tracking-[0.14px] text-[#526279]">
                  Target language
                </span>
                <DrawerMultiSelectSection
                  placeholder="Select"
                  options={targetLanguageOptions}
                  selectedValues={draftFilters.target_language_ids.map(String)}
                  onChange={(values) =>
                    onDraftChange({
                      ...draftFilters,
                      target_language_ids: values.map(Number),
                    })
                  }
                  emptyText="No target languages found."
                />
              </section>

              <section className="box-border flex flex-col gap-2 rounded-lg border border-[#ECECEE] p-[10px]">
                <span className="px-0.5 text-[12px] font-medium leading-[15px] tracking-[0.14px] text-[#526279]">
                  Linguist
                </span>
                <DrawerMultiSelectSection
                  placeholder="Select"
                  options={linguistOptions}
                  selectedValues={draftFilters.linguist_ids.map(String)}
                  onChange={(values) =>
                    onDraftChange({
                      ...draftFilters,
                      linguist_ids: values.map(Number),
                    })
                  }
                  emptyText="No linguists found."
                />
              </section>

              <section className="box-border flex flex-col gap-2 rounded-lg border border-[#ECECEE] p-[10px]">
                <span className="px-0.5 text-[12px] font-medium leading-[15px] tracking-[0.14px] text-[#526279]">
                  Workflow
                </span>
                <DrawerMultiSelectSection
                  placeholder="Select"
                  options={workflowOptions}
                  selectedValues={draftFilters.workflow ? [draftFilters.workflow] : []}
                  singleSelect
                  onChange={(values) =>
                    onDraftChange({
                      ...draftFilters,
                      workflow: values[0],
                    })
                  }
                  emptyText="No workflows found."
                />
              </section>
            </div>
          </div>

          <div className="flex h-[68px] items-center justify-end gap-3 border-t border-[#F0F2F4] bg-white px-5 py-4">
            <button
              type="button"
              onClick={onReset}
              className="inline-flex h-9 w-[67px] items-center justify-center rounded-lg border border-[#F0F1F3] bg-[#FAFBFB] text-[13px] font-medium leading-4 text-[#384A65]"
            >
              Reset
            </button>
            <button
              type="button"
              onClick={onApply}
              className="inline-flex h-9 w-[60px] items-center justify-center rounded-lg bg-[#1FAA73] text-[13px] font-medium leading-4 text-white"
            >
              Apply
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function AssistantSparkleMark() {
  return (
    <span className="relative flex h-[18px] w-[18px] items-center justify-center">
      <img
        src="/mosaiq-ai-sparkle.svg"
        alt=""
        aria-hidden="true"
        className="h-[18px] w-[18px]"
      />
    </span>
  );
}

function AssistantBadgeIcon() {
  return (
    <div className="flex h-[52px] w-[52px] items-center justify-center rounded-[16px] bg-[#1FAA73] shadow-[4px_4px_16px_rgba(0,0,0,0.3)]">
      <img src="/mosaiq-chat-icon.svg" alt="" aria-hidden="true" className="h-[22px] w-[22px]" />
    </div>
  );
}

function AssistantMiniAvatar() {
  return (
    <div className="flex h-8 w-8 items-center justify-center rounded-[106px] bg-[linear-gradient(180deg,#1FAA73_0%,#00A061_100%)]">
      <img src="/mosaiq-chat-icon.svg" alt="" aria-hidden="true" className="h-4 w-4" />
    </div>
  );
}

function AssistantOrb() {
  return (
    <div className="relative h-36 w-36 shrink-0 overflow-hidden rounded-full bg-[radial-gradient(circle_at_72%_28%,rgba(255,255,255,0.96),rgba(255,255,255,0.28)_22%,rgba(172,184,255,0.72)_54%,rgba(197,211,255,0.84)_100%)] shadow-[inset_0_0_40px_rgba(255,255,255,0.45)]">
      <div className="absolute -left-5 -top-4 h-20 w-16 rotate-[-24deg] rounded-full bg-[rgba(201,154,255,0.48)] blur-2xl" />
      <div className="absolute right-4 top-6 h-24 w-16 rotate-[28deg] rounded-full bg-[rgba(255,255,255,0.72)] blur-2xl" />
      <div className="absolute bottom-2 left-6 h-20 w-24 rotate-[18deg] rounded-full bg-[rgba(132,160,255,0.36)] blur-2xl" />
    </div>
  );
}

function AssistantTypingDots() {
  return (
    <div className="inline-flex h-9 items-center rounded-[0px_16px_16px_16px] border border-[#E5EEFF] bg-white px-[26px] shadow-[0_1px_0_rgba(255,255,255,0.6)]">
      <div className="flex items-center gap-2">
        <span className="h-[10px] w-[10px] animate-pulse rounded-full bg-[#20242C]" />
        <span className="h-[10px] w-[10px] animate-pulse rounded-full bg-[#20242C] [animation-delay:120ms]" />
        <span className="h-[10px] w-[10px] animate-pulse rounded-full bg-[#20242C] [animation-delay:240ms]" />
      </div>
    </div>
  );
}

function AssistantSuggestionCard({
  label,
  onClick,
}: {
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex min-h-[70px] rounded-xl border border-[#D9E6FF] bg-white px-4 py-4 text-left text-[13px] font-normal leading-[1.45] tracking-[0.12px] text-[rgba(8,31,64,0.62)] transition-all hover:border-[#C8DAFF] hover:shadow-[0_10px_18px_rgba(80,141,255,0.08)]"
    >
      <span>{label}</span>
    </button>
  );
}

function AssistantSendButton({
  disabled,
  active,
  onClick,
}: {
  disabled: boolean;
  active?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className={`flex h-10 w-10 items-center justify-center rounded-[66px] transition-all ${
        active
          ? "bg-[linear-gradient(180deg,#00E289_0%,#009B5D_98.56%)] text-white shadow-[0_12px_28px_rgba(16,207,122,0.28)]"
          : "bg-[#F0F0F2] text-[#CBD2E1]"
      } ${disabled ? "cursor-not-allowed opacity-100" : "hover:scale-[1.02]"}`}
      aria-label="Send message"
    >
      <SendHorizontal className="h-5 w-5" strokeWidth={2.2} fill="currentColor" />
    </button>
  );
}

function AssistantPanel({
  mode,
  draft,
  userMessage,
  onClose,
  onDraftChange,
  onSubmit,
}: {
  mode: Exclude<AssistantMode, "closed">;
  draft: string;
  userMessage: string;
  onClose: () => void;
  onDraftChange: (value: string) => void;
  onSubmit: (value?: string) => void;
}) {
  const isWelcome = mode === "welcome";
  const canSend = draft.trim().length > 0;

  return (
    <div className="fixed bottom-6 right-6 z-40 w-[min(396px,calc(100vw-24px))] max-w-[396px]">
      <div className="relative h-[min(672px,calc(100vh-48px))] overflow-hidden rounded-[20px] border-4 border-white bg-[rgba(255,255,255,0.9)] shadow-[0_-8px_24px_rgba(0,0,0,0.06),0_4px_40px_rgba(0,0,0,0.16)] backdrop-blur-[16px]">
        <div className="pointer-events-none absolute left-1/2 top-[-95px] h-[414px] w-[414px] -translate-x-[calc(50%+195px)] rounded-full bg-[rgba(255,134,225,0.24)] blur-[180px]" />
        <div className="pointer-events-none absolute left-1/2 top-[-67px] h-[280px] w-[280px] translate-x-[24px] rounded-full bg-[rgba(80,141,255,0.3)] blur-[150px]" />
        <div className="pointer-events-none absolute bottom-[-18px] left-1/2 h-[280px] w-[280px] -translate-x-1/2 rounded-full bg-[rgba(0,89,255,0.18)] blur-[120px]" />

        <button
          type="button"
          onClick={onClose}
          className="absolute right-3 top-[14px] z-20 flex h-6 w-6 items-center justify-center rounded-[66px] bg-white text-[#081F40] transition-colors hover:bg-white"
          aria-label="Close MosAIQ AI"
        >
          <X className="h-[14px] w-[14px]" strokeWidth={1.5} />
        </button>

        {isWelcome ? (
          <div className="relative flex h-full flex-col px-4 pb-4 pt-8">
            <div className="flex flex-1 flex-col">
              <div className="flex flex-col items-center gap-7 px-3 pt-2">
                <div className="flex flex-col items-center gap-3.5">
                  <div className="flex items-center gap-3 text-[#102A57]">
                    <h3 className="text-[22px] font-medium leading-[1.18]">MosAIQ AI</h3>
                    <AssistantSparkleMark />
                  </div>

                  <p className="max-w-[324px] text-center text-[12px] leading-[1.5] tracking-[0.12px] text-[#5F6778]">
                    Hello John. I can help you analyze quality performance and detect friction points.
                  </p>
                </div>

                <AssistantOrb />
              </div>

              <div className="mt-auto grid grid-cols-2 gap-4 px-1">
                {assistantSuggestions.map((suggestion) => (
                  <AssistantSuggestionCard
                    key={suggestion}
                    label={suggestion}
                    onClick={() => onSubmit(suggestion)}
                  />
                ))}
              </div>
            </div>

            <div className="mt-5 flex items-center gap-3 px-1">
              <div className="flex h-12 flex-1 items-center rounded-xl border border-[#D9E6FF] bg-white px-4">
                <input
                  value={draft}
                  onChange={(event) => onDraftChange(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && canSend) {
                      event.preventDefault();
                      onSubmit();
                    }
                  }}
                  placeholder="What can I assist you with today?"
                  className="w-full border-none bg-transparent text-[13px] leading-5 tracking-[0.12px] text-[#081F40] outline-none placeholder:text-[#98A2B3]"
                />
              </div>
              <AssistantSendButton disabled={!canSend} onClick={() => onSubmit()} />
            </div>
          </div>
        ) : (
          <div className="relative flex h-full flex-col">
            <div className="flex h-[50px] items-center border-b border-[#E5EEFF] px-2 pl-4 text-[#102A57]">
              <div className="flex items-center gap-2">
                <h3 className="text-[16px] font-medium leading-[1.6] text-[#081F40]">MosAIQ AI</h3>
                <span className="text-[#21B67E]">
                  <AssistantSparkleMark />
                </span>
              </div>
            </div>

            <div className="flex min-h-0 flex-1 flex-col bg-[linear-gradient(180deg,rgba(241,236,255,0.64)_0%,rgba(247,249,255,0.9)_100%)] px-0">
              <div className="flex h-[348px] flex-col items-center gap-5 pt-5">
                <div className="flex w-full justify-end px-4 pl-14">
                  <div className="max-w-[303px] rounded-[16px_0px_16px_16px] bg-[#081F40] px-[14px] py-2 text-[14px] font-normal leading-[1.43] tracking-[0.17px] text-white">
                    {userMessage}
                  </div>
                </div>

                <div className="flex w-full items-start gap-2 px-4">
                  <AssistantMiniAvatar />
                  {mode === "typing" ? (
                    <AssistantTypingDots />
                  ) : (
                    <div className="max-w-[284px] rounded-[0px_16px_16px_16px] border border-[#E5EEFF] bg-white px-[14px] py-2 text-[14px] font-normal leading-[23px] tracking-[0.17px] text-[#5F6778]">
                      {assistantReply}
                    </div>
                  )}
                </div>
              </div>

              <div className="mt-auto flex h-[76px] items-start gap-2 bg-white px-4 py-4 shadow-[0_-8px_32px_rgba(0,0,0,0.04)]">
                <div className="flex h-11 flex-1 items-center rounded-xl border border-[#E5EEFF] bg-white px-4 py-3">
                  <input
                    value={draft}
                    onChange={(event) => onDraftChange(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && canSend) {
                        event.preventDefault();
                        onSubmit();
                      }
                    }}
                    placeholder="Type your message here"
                    className="w-full border-none bg-transparent text-[14px] font-normal leading-[1.43] tracking-[0.17px] text-[#16181C] outline-none placeholder:text-[#98A2B3]"
                  />
                </div>
                <AssistantSendButton
                  disabled={!canSend}
                  active={canSend}
                  onClick={() => onSubmit()}
                />
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function AnalyticsStat({ card }: { card: AnalyticsStatCard }) {
  const isTrendUp = card.trend === "up";
  const isTrendDown = card.trend === "down";

  return (
    <div className="flex min-h-[83px] flex-1 flex-col gap-4 rounded-xl border border-[rgba(8,31,64,0.04)] bg-[rgba(8,31,64,0.02)] p-[18px]">
      <span className="text-[11px] font-medium uppercase leading-[13px] text-[rgba(8,31,64,0.8)]">
        {card.label}
      </span>

      <div className="flex flex-wrap items-center gap-3">
        <span className="text-[15px] font-semibold leading-[18px] text-[#081F40]">
          {card.value}
        </span>

        <span
          className={`inline-flex items-center gap-1 text-[12px] leading-[15px] ${
            isTrendUp
              ? "font-medium text-[#04A740]"
              : isTrendDown
                ? "font-medium text-[#EF4444]"
                : "font-normal text-[rgba(8,31,64,0.8)]"
          }`}
        >
          {isTrendUp ? <TrendingUp className="h-[10px] w-[10px]" fill="currentColor" /> : null}
          {isTrendDown ? <TrendingDown className="h-[10px] w-[10px]" fill="currentColor" /> : null}
          {card.secondary}
        </span>
      </div>
    </div>
  );
}

function AnalyticsCard({
  title,
  children,
  legend,
  showAction = true,
  onExpand,
}: {
  title: string;
  children: ReactNode;
  legend?: ReactNode;
  showAction?: boolean;
  onExpand?: () => void;
}) {
  return (
    <div className="flex min-h-[360px] flex-col rounded-[14px] border border-[rgba(8,31,64,0.06)] bg-white p-[18px]">
      <div className="mb-6 flex items-start justify-between gap-4">
        <div className="flex flex-wrap items-center gap-6">
          <h3 className="text-[15px] font-semibold leading-[18px] text-[#081F40]">
            {title}
          </h3>
          {legend}
        </div>
        {showAction ? (
          <button
            type="button"
            className="inline-flex h-4 w-4 items-center justify-center text-[rgba(56,74,101,0.7)] transition-colors hover:text-[#384A65]"
            aria-label={`Expand ${title}`}
            onClick={onExpand}
          >
            <Maximize2 className="h-4 w-4" strokeWidth={1.8} />
          </button>
        ) : null}
      </div>
      <div className="min-h-0 flex-1">{children}</div>
    </div>
  );
}

function AnalyticsCardState({
  loading,
  hasData,
  emptyMessage,
  children,
}: {
  loading: boolean;
  hasData: boolean;
  emptyMessage: string;
  children: ReactNode;
}) {
  if (loading) {
    return <Skeleton className="h-full min-h-[220px] w-full rounded-[12px]" />;
  }

  if (!hasData) {
    return (
      <div className="flex h-full min-h-[220px] items-center justify-center text-center text-[13px] text-[#526279]">
        {emptyMessage}
      </div>
    );
  }

  return <>{children}</>;
}

function renderSummaryLine(fragments: SummaryFragment[], index: number) {
  return (
    <li key={index} className="flex items-start gap-3">
      <span className="mt-[10px] h-1.5 w-1.5 shrink-0 rounded-full bg-[#5B6982]" />
      <span className="text-[13px] font-medium leading-5 text-[#526279]">
        {fragments.map((fragment, fragmentIndex) => (
          <span
            key={`${index}-${fragmentIndex}`}
            className={fragment.strong ? "font-semibold text-[#526279]" : undefined}
          >
            {fragment.text}
          </span>
        ))}
      </span>
    </li>
  );
}

function getMetricTrend(metric: JobMetric) {
  const direction = metric.delta >= 0 ? "up" : "down";
  const isPositive =
    (metric.positiveWhen === "high" && metric.delta >= 0) ||
    (metric.positiveWhen === "low" && metric.delta < 0);

  return {
    direction,
    color: isPositive ? "#15A34A" : "#EF4444",
    label: `${Math.abs(metric.delta)}%`,
  };
}

function JobsEfficiencyMetric({ metric }: { metric: JobMetric }) {
  const trend = getMetricTrend(metric);
  const TrendIcon = trend.direction === "up" ? TrendingUp : TrendingDown;

  return (
    <div className="flex min-w-[120px] flex-col gap-[6px]">
      <div className="flex items-center gap-3">
        <span className="text-[13px] leading-[15px] tracking-[0.14px] text-[#526279]">
          {metric.value}%
        </span>
        <span
          className="inline-flex items-center gap-1 text-[12px] leading-[15px]"
          style={{ color: trend.color }}
        >
          <TrendIcon className="h-[10px] w-[10px]" fill="currentColor" />
          {trend.label}
        </span>
      </div>
      <div className="h-1 w-20 overflow-hidden rounded-full bg-[rgba(8,31,64,0.06)]">
        <div
          className="h-full rounded-full bg-[rgba(8,31,64,0.5)]"
          style={{ width: `${Math.max(2, Math.min(metric.value, 100))}%` }}
        />
      </div>
    </div>
  );
}

function JobsEfficiencyTable({ rows }: { rows: JobsEfficiencyRow[] }) {
  return (
    <div className="overflow-x-auto rounded-b-[14px]">
      <div className="min-w-[1120px]">
        <div className="grid grid-cols-[minmax(260px,1.4fr)_160px_repeat(3,minmax(180px,1fr))_120px] items-center gap-4 bg-[#F7F8F9] px-5 py-3 text-[12px] font-medium uppercase leading-[15px] text-[rgba(8,31,64,0.7)]">
          <span>Job</span>
          <span>Score</span>
          <span>AI Precision</span>
          <span>Trans. Pushback</span>
          <span>Reviewer Hold</span>
          <span>Arbitration</span>
        </div>

        {rows.length === 0 ? (
          <div className="bg-white px-5 py-10 text-center text-[13px] text-[#526279]">
            No jobs match your search.
          </div>
        ) : (
          rows.map((row, index) => (
            <div
              key={row.id}
              className={`grid grid-cols-[minmax(260px,1.4fr)_160px_repeat(3,minmax(180px,1fr))_120px] items-center gap-4 border-b border-[rgba(8,31,64,0.06)] bg-white px-5 py-[18px] ${
                index === rows.length - 1 ? "border-b-0" : ""
              }`}
            >
              <div className="min-w-0 pr-4 text-[13px] font-medium leading-4 text-[#081F40]">
                {row.job}
              </div>
              <div className="text-[13px] leading-[15px] tracking-[0.14px] text-[#081F40]">
                {row.score}%
              </div>
              <JobsEfficiencyMetric metric={row.aiPrecision} />
              <JobsEfficiencyMetric metric={row.transPushback} />
              <JobsEfficiencyMetric metric={row.reviewerHold} />
              <JobsEfficiencyMetric metric={row.arbitration} />
            </div>
          ))
        )}
      </div>
    </div>
  );
}

export function ClientAnalyticsTab({ clientId }: { clientId: number }) {
  const [jobSearch, setJobSearch] = useState("");
  const debouncedJobSearch = useDebouncedValue(jobSearch.trim(), 500);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [expandedCard, setExpandedCard] = useState<
    "error-breakdown" | "quality" | "project-risk" | null
  >(null);
  const [assistantMode, setAssistantMode] = useState<AssistantMode>("closed");
  const [assistantDraft, setAssistantDraft] = useState("");
  const [assistantUserMessage, setAssistantUserMessage] = useState("");
  const [appliedFilters, setAppliedFilters] = useState<FilterState>({
    ...getDefaultDateRange(),
    granularity: "weekly",
    project_ids: [],
    source_language_ids: [],
    target_language_ids: [],
    linguist_ids: [],
  });
  const [draftFilters, setDraftFilters] = useState<FilterState>({
    ...getDefaultDateRange(),
    granularity: "weekly",
    project_ids: [],
    source_language_ids: [],
    target_language_ids: [],
    linguist_ids: [],
  });
  const [projects, setProjects] = useState<AnalyticsFilterProject[]>([]);
  const [sourceLanguages, setSourceLanguages] = useState<AnalyticsFilterLanguage[]>([]);
  const [targetLanguages, setTargetLanguages] = useState<AnalyticsFilterLanguage[]>([]);
  const [linguists, setLinguists] = useState<AnalyticsFilterLinguist[]>([]);
  const [workflows, setWorkflows] = useState<AnalyticsFilterWorkflow[]>([]);
  const [granularities, setGranularities] = useState<AnalyticsFilterGranularity[]>([
    { value: "daily", label: "Daily" },
    { value: "weekly", label: "Weekly" },
    { value: "monthly", label: "Monthly" },
  ]);
  const [summaryCards, setSummaryCards] = useState<AnalyticsStatCard[]>([]);
  const [errorBreakdownData, setErrorBreakdownData] = useState<
    Array<ErrorBreakdownItem & { name: string }>
  >([]);
  const [qualityChartData, setQualityChartData] = useState<Record<string, string | number>[]>([]);
  const [qualityLegend, setQualityLegend] = useState<
    Array<{ key: string; label: string; color: string }>
  >([]);
  const [riskMatrix, setRiskMatrix] = useState<RiskMatrixResponse["data"] | null>(null);
  const [analyticsInsights, setAnalyticsInsights] = useState<string[]>([]);
  const [jobsRows, setJobsRows] = useState<JobsEfficiencyRow[]>([]);
  const [jobsPagination, setJobsPagination] = useState<AnalyticsPagination | null>(null);
  const [jobsPage, setJobsPage] = useState(1);
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [jobsLoading, setJobsLoading] = useState(true);

  useEffect(() => {
    if (assistantMode !== "typing") return;

    const timeoutId = window.setTimeout(() => {
      setAssistantMode("chat");
    }, 1200);

    return () => window.clearTimeout(timeoutId);
  }, [assistantMode]);

  useEffect(() => {
    setJobsPage(1);
  }, [debouncedJobSearch]);

  useEffect(() => {
    if (!filtersOpen) return;
    setDraftFilters(appliedFilters);
  }, [appliedFilters, filtersOpen]);

  useEffect(() => {
    if (!filtersOpen) return;

    let isMounted = true;

    const loadFilterOptions = async () => {
      try {
        const response = await getClientAnalyticsFilters(clientId);

        if (!isMounted) return;

        setProjects(response?.data?.projects || []);
        setSourceLanguages(response?.data?.source_languages || []);
        setTargetLanguages(response?.data?.target_languages || []);
        setLinguists(response?.data?.linguists || []);
        setWorkflows(response?.data?.workflows || []);
        setGranularities(
          response?.data?.granularities?.length
            ? response.data.granularities
            : [
                { value: "daily", label: "Daily" },
                { value: "weekly", label: "Weekly" },
                { value: "monthly", label: "Monthly" },
              ]
        );
      } catch (error: any) {
        if (!isMounted) return;
        toast.error(error?.message || "Failed to load analytics filters");
      }
    };

    loadFilterOptions();

    return () => {
      isMounted = false;
    };
  }, [clientId, filtersOpen]);

  useEffect(() => {
    let isMounted = true;

    const loadDashboard = async () => {
      try {
        setDashboardLoading(true);

        const commonParams = { ...appliedFilters };

        const [summaryResponse, breakdownResponse, trendResponse, riskResponse, insightsResponse] =
          await Promise.all([
            getClientAnalyticsSummary(clientId, commonParams),
            getClientAnalyticsErrorBreakdown(clientId, commonParams),
            getClientAnalyticsQualityTrend(clientId, commonParams),
            getClientAnalyticsRiskMatrix(clientId, commonParams),
            getClientAnalyticsInsights(clientId, commonParams),
          ]);

        if (!isMounted) return;

        const nextSummaryCards: AnalyticsStatCard[] = [
          {
            label: "AVG QUALITY SCORE",
            value: formatPercent(summaryResponse?.data?.avg_quality_score),
            secondary: `${Math.abs(summaryResponse?.data?.avg_quality_score_delta ?? 0).toFixed(1)}% vs last period`,
            trend:
              (summaryResponse?.data?.avg_quality_score_delta ?? 0) === 0
                ? undefined
                : (summaryResponse?.data?.avg_quality_score_delta ?? 0) > 0
                  ? "up"
                  : "down",
          },
          {
            label: "PASS RATE",
            value: formatPercent(summaryResponse?.data?.pass_rate),
            secondary: `${summaryResponse?.data?.jobs_passed ?? 0}/${summaryResponse?.data?.jobs_processed ?? 0} Jobs processed`,
          },
          {
            label: "TOTAL VOLUME",
            value: formatWords(summaryResponse?.data?.total_volume_words),
            secondary: "Words",
          },
          {
            label: "TOP ERROR",
            value: summaryResponse?.data?.top_error?.category
              ? toTitleCase(summaryResponse.data.top_error.category)
              : "N/A",
            secondary: summaryResponse?.data?.top_error
              ? `${Math.abs(summaryResponse.data.top_error.delta_percent ?? 0).toFixed(1)}% vs last period`
              : "No error data",
            trend:
              summaryResponse?.data?.top_error &&
              (summaryResponse.data.top_error.delta_percent ?? 0) !== 0
                ? (summaryResponse.data.top_error.delta_percent ?? 0) > 0
                  ? "down"
                  : "up"
                : undefined,
          },
        ];

        const nextErrorBreakdown = (breakdownResponse?.data || []).map((item) => ({
          ...item,
          name: item.category || "Unknown",
        })).slice(0, 6);

        const nextQualityLegend = (trendResponse?.data || []).map((series, index) => ({
          key: series.language_code,
          label: series.language,
          color: QUALITY_SERIES_COLORS[index % QUALITY_SERIES_COLORS.length],
        }));

        const chartMap = new Map<string, Record<string, string | number>>();
        (trendResponse?.data || []).forEach((series) => {
          (series.data_points || []).forEach((point) => {
            const existing = chartMap.get(point.period) || {
              period: point.period,
              date: formatPeriodLabel(point.period),
            };
            existing[series.language_code] = point.avg_score;
            chartMap.set(point.period, existing);
          });
        });

        setSummaryCards(nextSummaryCards);
        setErrorBreakdownData(nextErrorBreakdown);
        setQualityLegend(nextQualityLegend);
        setQualityChartData(
          Array.from(chartMap.entries())
            .sort(([left], [right]) => new Date(left).getTime() - new Date(right).getTime())
            .map(([, value]) => value)
        );
        setRiskMatrix(riskResponse.data);
        setAnalyticsInsights(insightsResponse.data?.insights || []);
      } catch (error: any) {
        if (!isMounted) return;
        toast.error(error?.message || "Failed to load client analytics");
      } finally {
        if (isMounted) {
          setDashboardLoading(false);
        }
      }
    };

    loadDashboard();

    return () => {
      isMounted = false;
    };
  }, [appliedFilters, clientId]);

  useEffect(() => {
    let isMounted = true;

    const loadJobs = async () => {
      try {
        setJobsLoading(true);

        const response = await getClientAnalyticsJobsEfficiency(clientId, {
          ...appliedFilters,
          page: jobsPage,
          page_size: DEFAULT_PAGE_SIZE,
          search: debouncedJobSearch || undefined,
        });

        if (!isMounted) return;

        setJobsRows(
          (response.data || []).map((item: JobsEfficiencyItem) => ({
            id: item.job_id,
            job: item.job_name,
            score: item.score,
            aiPrecision: {
              value: item.ai_precision,
              delta: item.ai_precision_delta,
              positiveWhen: "high",
            },
            transPushback: {
              value: item.translator_pushback,
              delta: item.translator_pushback_delta,
              positiveWhen: "low",
            },
            reviewerHold: {
              value: item.reviewer_hold,
              delta: item.reviewer_hold_delta,
              positiveWhen: "low",
            },
            arbitration: {
              value: item.arbitration,
              delta: item.arbitration_delta,
              positiveWhen: "low",
            },
          }))
        );
        setJobsPagination(response.pagination || null);
      } catch (error: any) {
        if (!isMounted) return;
        toast.error(error?.message || "Failed to load jobs efficiency");
      } finally {
        if (isMounted) {
          setJobsLoading(false);
        }
      }
    };

    loadJobs();

    return () => {
      isMounted = false;
    };
  }, [appliedFilters, clientId, debouncedJobSearch, jobsPage]);

  const handleAssistantSubmit = (override?: string) => {
    const nextMessage = (override ?? assistantDraft).trim();
    if (!nextMessage) return;

    setAssistantUserMessage(nextMessage);
    setAssistantDraft("");
    setAssistantMode("typing");
  };

  const riskColumns = (riskMatrix?.languages || []).map((language) => language.code.toUpperCase());
  const riskRows = (riskMatrix?.projects || []).map((project) => ({
    project: project.project_name,
    values: (riskMatrix?.languages || []).map((language) => project.languages?.[language.code] ?? 0),
  }));
  // Language-level roll-up across all projects — pinned at the top of the grid
  // to answer the client spec's "compare which languages perform better or
  // worse" requirement at a glance.
  const riskOverallRow = riskMatrix?.overall_by_language
    ? {
        project: "All projects",
        values: (riskMatrix.languages || []).map((language) => {
          const entry = riskMatrix.overall_by_language?.[language.code];
          return entry?.avg_quality_score ?? 0;
        }),
      }
    : null;

  const qualityLegendNode = (
    <div className="flex flex-wrap items-center gap-5">
      {qualityLegend.map((item) => (
        <div key={item.key} className="flex items-center gap-2 text-[12px] leading-[15px] text-[#526279]">
          <span className="relative flex h-[10px] w-[18px] items-center justify-center">
            <span className="h-[2px] w-[18px]" style={{ backgroundColor: item.color }} />
            <span
              className="absolute h-[10px] w-[10px] rounded-full"
              style={{ backgroundColor: item.color }}
            />
          </span>
          {item.label}
        </div>
      ))}
    </div>
  );

  const totalRiskColumns = Math.max(riskColumns.length, 1);
  const riskGridTemplateColumns = `minmax(180px,1.2fr) repeat(${totalRiskColumns}, minmax(64px,1fr))`;
  const riskExpandedGridTemplateColumns = `minmax(240px,1.2fr) repeat(${totalRiskColumns}, minmax(72px,1fr))`;

  const renderErrorBreakdownChart = (heightClass: string, expanded = false) => (
    <AnalyticsCardState
      loading={dashboardLoading}
      hasData={errorBreakdownData.length > 0}
      emptyMessage="No error breakdown data available for this period."
    >
      <div className={heightClass}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={errorBreakdownData}
            margin={{ top: 6, right: expanded ? 8 : 4, left: expanded ? 12 : 10, bottom: expanded ? 12 : 10 }}
            barCategoryGap={24}
          >
            <CartesianGrid vertical={false} stroke="rgba(8,31,64,0.06)" />
            <XAxis
              dataKey="name"
              tickLine={false}
              axisLine={false}
              interval={0}
              tickMargin={10}
              height={expanded ? 56 : 50}
              tick={(props) => <ErrorBreakdownXAxisTick {...props} expanded={expanded} />}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              width={expanded ? 44 : 38}
              tickMargin={12}
              tickFormatter={formatVolumeTick}
              tick={{ fill: "rgba(8,31,64,0.7)", fontSize: 12 }}
            />
            <Tooltip
              cursor={{ fill: "rgba(8,31,64,0.04)" }}
              formatter={(value: number, name: string) => [value.toLocaleString(), toTitleCase(name)]}
            />
            <Bar dataKey="minor" stackId="errors" fill="#1558E8" radius={[0, 0, 0, 0]} maxBarSize={expanded ? 48 : 36} />
            <Bar dataKey="major" stackId="errors" fill="#FFA600" radius={[0, 0, 0, 0]} maxBarSize={expanded ? 48 : 36} />
            <Bar dataKey="critical" stackId="errors" fill="#F24343" radius={[4, 4, 0, 0]} maxBarSize={expanded ? 48 : 36} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </AnalyticsCardState>
  );

  const renderQualityChart = (heightClass: string, expanded = false) => (
    <AnalyticsCardState
      loading={dashboardLoading}
      hasData={qualityChartData.length > 0 && qualityLegend.length > 0}
      emptyMessage="No quality trend data available for this period."
    >
      <div className="flex h-full flex-col">
        <div className={heightClass}>
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={qualityChartData} margin={{ top: 6, right: expanded ? 8 : 0, left: expanded ? 0 : -24, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="rgba(8,31,64,0.06)" />
              <XAxis
                dataKey="date"
                tickLine={false}
                axisLine={false}
                tickMargin={14}
                tick={{ fill: "#526279", fontSize: 12 }}
              />
              <YAxis
                domain={[0, 100]}
                ticks={[0, 25, 50, 75, 100]}
                tickLine={false}
                axisLine={false}
                tickMargin={16}
                tick={{ fill: "rgba(8,31,64,0.7)", fontSize: 12 }}
              />
              <Tooltip
                cursor={{ stroke: "rgba(8,31,64,0.08)", strokeWidth: 1 }}
                formatter={(value: number, name: string) => [Number(value).toFixed(1), name]}
                labelFormatter={(label: string) => `Period: ${label}`}
              />
              {qualityLegend.map((item) => (
                <Line
                  key={item.key}
                  type="monotone"
                  dataKey={item.key}
                  name={item.label}
                  stroke={item.color}
                  strokeWidth={1.8}
                  dot={false}
                  activeDot={{ r: 4 }}
                  connectNulls
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-x-8 gap-y-3 text-[12px] leading-[15px] text-[#526279]">
          <span className="font-normal text-[rgba(8,31,64,0.8)]">Target languages:</span>
          {qualityLegendNode}
        </div>
      </div>
    </AnalyticsCardState>
  );

  const renderRiskMatrix = (expanded = false) => (
    <AnalyticsCardState
      loading={dashboardLoading}
      hasData={Boolean(riskMatrix?.languages?.length && riskMatrix?.projects?.length)}
      emptyMessage="No language quality data available for this period."
    >
        <div className={`flex h-full gap-3 ${expanded ? "h-[min(64vh,560px)]" : ""}`}>
        <div className="min-w-0 flex-1">
          <div
            className="mb-2 grid items-center gap-1"
            style={{
              gridTemplateColumns: expanded
                ? riskExpandedGridTemplateColumns
                : riskGridTemplateColumns,
            }}
          >
            <div />
            {riskColumns.map((column) => (
              <div
                key={column}
                className="text-center text-[12px] leading-[15px] uppercase text-[rgba(8,31,64,0.7)]"
              >
                {column}
              </div>
            ))}
          </div>

          <div className={`space-y-1 ${expanded ? "overflow-y-auto pr-1" : ""}`}>
            {riskOverallRow ? (
              <div
                className="grid items-stretch gap-1 border-b border-[#ECECEE] pb-1 mb-1"
                style={{
                  gridTemplateColumns: expanded
                    ? riskExpandedGridTemplateColumns
                    : riskGridTemplateColumns,
                }}
              >
                <div className="flex items-center pr-4 text-[12px] leading-[15px] font-semibold text-[#081F40]">
                  {riskOverallRow.project}
                </div>
                {riskOverallRow.values.map((value, cellIndex) => (
                  <div
                    key={`overall-${cellIndex}`}
                    className="flex h-12 items-center justify-center rounded-[6px] text-[12px] font-semibold text-white"
                    style={{ backgroundColor: getRiskCellColor(value) }}
                  >
                    {value > 0 ? `${value.toFixed(1)}%` : "—"}
                  </div>
                ))}
              </div>
            ) : null}
            {riskRows.map((row, rowIndex) => (
              <div
                key={`${row.project}-${rowIndex}`}
                className="grid items-stretch gap-1"
                style={{
                  gridTemplateColumns: expanded
                    ? riskExpandedGridTemplateColumns
                    : riskGridTemplateColumns,
                }}
              >
                <div className="flex items-center pr-4 text-[12px] leading-[15px] text-[#526279]">
                  {row.project}
                </div>
                {row.values.map((value, cellIndex) => (
                  <div
                    key={`${row.project}-${cellIndex}`}
                    className="flex h-12 items-center justify-center rounded-[6px] text-[12px] text-white"
                    style={{ backgroundColor: getRiskCellColor(value) }}
                  >
                    {value > 0 ? `${value.toFixed(1)}%` : "—"}
                  </div>
                ))}
              </div>
            ))}
          </div>
        </div>

        <div className="flex items-stretch gap-2">
          <div className="flex w-2 flex-col overflow-hidden rounded-[1px]">
            <div className="flex-1 bg-[#0C442E]" />
            <div className="flex-1 bg-[#136645]" />
            <div className="flex-1 bg-[#19885C]" />
            <div className="flex-1 bg-[#35B381]" />
          </div>
          <div className="flex flex-col justify-between text-[12px] leading-[15px] text-[#526279]">
            <span>90+</span>
            <span>80-89</span>
            <span>70-79</span>
            <span>&lt;70</span>
          </div>
        </div>
      </div>
    </AnalyticsCardState>
  );

  const expandedCardConfig = (() => {
    switch (expandedCard) {
      case "error-breakdown":
        return {
          title: "Error breakdown",
          legend: (
            <div className="flex flex-wrap items-center gap-5">
              <div className="flex items-center gap-2 text-[12px] leading-[15px] text-[rgba(8,31,64,0.7)]">
                <span className="h-[10px] w-[10px] rounded-full bg-[#F24343]" />
                Critical
              </div>
              <div className="flex items-center gap-2 text-[12px] leading-[15px] text-[rgba(8,31,64,0.7)]">
                <span className="h-[10px] w-[10px] rounded-full bg-[#FFA600]" />
                Major
              </div>
              <div className="flex items-center gap-2 text-[12px] leading-[15px] text-[rgba(8,31,64,0.7)]">
                <span className="h-[10px] w-[10px] rounded-full bg-[#1558E8]" />
                Minor
              </div>
            </div>
          ),
          content: renderErrorBreakdownChart("h-[min(64vh,560px)]", true),
        };
      case "quality":
        return {
          title: "Quality",
          legend: qualityLegendNode,
          content: renderQualityChart("h-[min(64vh,560px)]", true),
        };
      case "project-risk":
        return {
          title: "Language quality matrix",
          legend: null,
          content: renderRiskMatrix(true),
        };
      default:
        return null;
    }
  })();

  const paginationPages = (() => {
    const totalPages = jobsPagination?.total_pages || 0;
    if (totalPages <= 0) return [];

    return Array.from({ length: totalPages }, (_, index) => index + 1).slice(0, 7);
  })();

  const handleApplyFilters = () => {
    if (!draftFilters.date_from || !draftFilters.date_to) {
      toast.error("Please select both date filters");
      return;
    }

    if (draftFilters.date_from > draftFilters.date_to) {
      toast.error("Date from cannot be after date to");
      return;
    }

    setAppliedFilters(draftFilters);
    setJobsPage(1);
    setFiltersOpen(false);
  };

  const handleResetFilters = () => {
    const nextFilters: FilterState = {
      ...getDefaultDateRange(),
      granularity: "weekly",
      project_ids: [],
      source_language_ids: [],
      target_language_ids: [],
      linguist_ids: [],
    };
    setDraftFilters(nextFilters);
    setAppliedFilters(nextFilters);
    setJobsPage(1);
    setFiltersOpen(false);
  };

  return (
    <section className="flex flex-col gap-4 font-[Inter,sans-serif]">
      <div className="flex flex-wrap items-center justify-end gap-3">
        <GranularitySelector
          value={appliedFilters.granularity}
          options={granularities}
          onChange={(value) => {
            setAppliedFilters((current) => ({
              ...current,
              granularity: value,
            }));
            setDraftFilters((current) => ({
              ...current,
              granularity: value,
            }));
            setJobsPage(1);
          }}
        />
        <button
          type="button"
          onClick={() => setFiltersOpen(true)}
          className="inline-flex h-9 w-[83px] items-center justify-between rounded-lg border border-[#ECECEE] bg-[#FAFBFB] px-[10px] text-[13px] font-normal leading-4 tracking-[0.14px] text-[#384B65] transition-colors hover:bg-[#F4F6F8]"
        >
          <span>Filters</span>
          <img src="/filter.svg" alt="" aria-hidden="true" className="h-[14px] w-[14px]" />
        </button>
      </div>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 2xl:grid-cols-4">
        {dashboardLoading && summaryCards.length === 0
          ? Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-[83px] rounded-xl" />
            ))
          : summaryCards.map((card) => <AnalyticsStat key={card.label} card={card} />)}
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
        <AnalyticsCard
          title="Error breakdown"
          legend={
            <div className="flex flex-wrap items-center gap-5">
              <div className="flex items-center gap-2 text-[12px] leading-[15px] text-[rgba(8,31,64,0.7)]">
                <span className="h-[10px] w-[10px] rounded-full bg-[#F24343]" />
                Critical
              </div>
              <div className="flex items-center gap-2 text-[12px] leading-[15px] text-[rgba(8,31,64,0.7)]">
                <span className="h-[10px] w-[10px] rounded-full bg-[#FFA600]" />
                Major
              </div>
              <div className="flex items-center gap-2 text-[12px] leading-[15px] text-[rgba(8,31,64,0.7)]">
                <span className="h-[10px] w-[10px] rounded-full bg-[#1558E8]" />
                Minor
              </div>
            </div>
          }
          onExpand={() => setExpandedCard("error-breakdown")}
        >
          {renderErrorBreakdownChart("h-[250px]")}
        </AnalyticsCard>

        <AnalyticsCard title="Quality" onExpand={() => setExpandedCard("quality")}>
          {renderQualityChart("h-[250px]")}
        </AnalyticsCard>

        <AnalyticsCard
          title="Language quality matrix"
          onExpand={() => setExpandedCard("project-risk")}
        >
          {renderRiskMatrix(false)}
        </AnalyticsCard>

        <AnalyticsCard title="Analytics summary" showAction={false}>
          <AnalyticsCardState
            loading={dashboardLoading}
            hasData={analyticsInsights.length > 0}
            emptyMessage="No analytics insights available for this period."
          >
            <ul className="space-y-7">
              {analyticsInsights.map((insight, index) =>
                renderSummaryLine([{ text: insight }], index)
              )}
            </ul>
          </AnalyticsCardState>
        </AnalyticsCard>
      </div>

      <Dialog open={expandedCard !== null} onOpenChange={(open) => !open && setExpandedCard(null)}>
        <DialogContent
          hideClose
          className="!max-w-[1100px] overflow-hidden border border-[rgba(8,31,64,0.08)] bg-white p-0 shadow-[0_24px_80px_rgba(8,31,64,0.22)] w-[calc(100vw-32px)]"
        >
          {expandedCardConfig ? (
            <div className="flex max-h-[calc(100vh-32px)] flex-col">
              <div className="flex items-start justify-between border-b border-[rgba(8,31,64,0.06)] px-6 py-5">
                <div className="flex items-center gap-6">
                  <DialogTitle className="text-[18px] font-semibold leading-[22px] text-[#081F40]">
                    {expandedCardConfig.title}
                  </DialogTitle>
                  {expandedCardConfig.legend}
                </div>
                <button
                  type="button"
                  onClick={() => setExpandedCard(null)}
                  className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[rgba(56,74,101,0.7)] transition-colors hover:bg-[rgba(8,31,64,0.04)] hover:text-[#081F40]"
                  aria-label="Close expanded chart"
                >
                  <Maximize2 className="h-4 w-4" strokeWidth={1.8} />
                </button>
              </div>
              <div className="px-6 py-6">{expandedCardConfig.content}</div>
            </div>
          ) : null}
        </DialogContent>
      </Dialog>

      <FiltersDrawer
        open={filtersOpen}
        onOpenChange={setFiltersOpen}
        draftFilters={draftFilters}
        onDraftChange={setDraftFilters}
        onApply={handleApplyFilters}
        onReset={handleResetFilters}
        projects={projects}
        sourceLanguages={sourceLanguages}
        targetLanguages={targetLanguages}
        linguists={linguists}
        workflows={workflows}
      />

      {assistantMode === "closed" ? (
        <button
          type="button"
          onClick={() => setAssistantMode("welcome")}
          className="fixed bottom-6 right-6 z-40 rounded-[24px]"
          aria-label="Open MosAIQ AI assistant"
        >
          <AssistantBadgeIcon />
        </button>
      ) : (
        <AssistantPanel
          mode={assistantMode}
          draft={assistantDraft}
          userMessage={assistantUserMessage}
          onClose={() => {
            setAssistantMode("closed");
            setAssistantDraft("");
            setAssistantUserMessage("");
          }}
          onDraftChange={setAssistantDraft}
          onSubmit={handleAssistantSubmit}
        />
      )}

      <div className="overflow-hidden rounded-[14px] border border-[#F1F3F5] bg-white">
        <div className="flex items-center justify-between gap-4 px-4 pt-4">
          <h3 className="text-[15px] font-semibold leading-[18px] text-[#081F40]">
            Jobs efficiency
          </h3>

          <div className="flex h-9 w-full max-w-80 items-center gap-2 rounded-lg border border-[#EAECEF] px-[10px]">
            <Search className="h-[18px] w-[18px] text-[#526279]" strokeWidth={1.8} />
            <input
              type="text"
              value={jobSearch}
              onChange={(event) => setJobSearch(event.target.value)}
              placeholder="Search jobs"
              className="w-full border-none bg-transparent text-[13px] leading-[22px] text-[#081F40] outline-none placeholder:text-[rgba(8,31,64,0.7)]"
            />
          </div>
        </div>

        <div className="mt-[15px]">
          {jobsLoading ? (
            <div className="p-4">
              <Skeleton className="h-[360px] w-full rounded-[12px]" />
            </div>
          ) : (
            <JobsEfficiencyTable rows={jobsRows} />
          )}
        </div>

        <div className="flex items-center justify-center border-t border-[rgba(8,31,64,0.06)] bg-white px-4 py-3">
          <Pagination className="w-auto">
            <PaginationContent>
              <PaginationItem>
                <PaginationFirst
                  disabled={!jobsPagination || jobsPagination.current_page <= 1}
                  onClick={() => setJobsPage(1)}
                />
              </PaginationItem>
              <PaginationItem>
                <PaginationPrevious
                  disabled={!jobsPagination || !jobsPagination.has_previous}
                  onClick={() =>
                    setJobsPage((current) => Math.max(1, current - 1))
                  }
                />
              </PaginationItem>
              {paginationPages.map((page) => (
                <PaginationItem key={page}>
                  <PaginationLink
                    isActive={page === (jobsPagination?.current_page || 1)}
                    onClick={() => setJobsPage(page)}
                  >
                    {page}
                  </PaginationLink>
                </PaginationItem>
              ))}
              <PaginationItem>
                <PaginationNext
                  disabled={!jobsPagination || !jobsPagination.has_next}
                  onClick={() =>
                    setJobsPage((current) =>
                      jobsPagination?.total_pages
                        ? Math.min(jobsPagination.total_pages, current + 1)
                        : current
                    )
                  }
                />
              </PaginationItem>
              <PaginationItem>
                <PaginationLast
                  disabled={!jobsPagination || jobsPagination.current_page >= jobsPagination.total_pages}
                  onClick={() => {
                    if (jobsPagination?.total_pages) {
                      setJobsPage(jobsPagination.total_pages);
                    }
                  }}
                />
              </PaginationItem>
            </PaginationContent>
          </Pagination>
        </div>
      </div>
    </section>
  );
}
