"use client";

import React from "react";
import { Trash2, Copy, Pencil, Star } from "lucide-react";
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import type { Framework } from "@/types/quality";

const HEADER_STYLE =
  "px-3 py-3 text-left text-[12px] font-medium uppercase leading-[15px] text-[rgba(8,31,64,0.7)] lg:px-5";
const CELL_STYLE =
  "px-3 py-4 align-top text-[13px] leading-5 text-[#081F40] lg:px-5";

export default function QualityFrameworksTable({
  frameworks,
  className,
  onSetDefault,
  onDuplicate,
  onDisable,
  onEdit,
  onDelete,
}: {
  frameworks: Framework[];
  className?: string;
  onSetDefault?: (id: number) => void;
  onDuplicate?: (id: number) => void;
  onDisable?: (id: number) => void;
  onEdit?: (id: number) => void;
  onDelete?: (id: number) => void;
}) {
  return (
    <TooltipProvider delayDuration={150}>
    <div className={className}>
      <div
        className="overflow-hidden rounded-xl border bg-white"
        style={{ borderColor: "rgba(28, 51, 84, 0.06)" }}
      >
        <div className="w-full">
          <table className="w-full border-collapse table-fixed">
            <colgroup>
              <col style={{ width: "18%" }} />
              <col style={{ width: "8%" }} />
              <col style={{ width: "8%" }} />
              <col style={{ width: "8%" }} />
              <col style={{ width: "14%" }} />
              <col style={{ width: "12%" }} />
              <col style={{ width: "10%" }} />
              <col style={{ width: "7%" }} />
              <col style={{ width: "7%" }} />
              <col style={{ width: "8%" }} />
            </colgroup>

            <thead>
              <tr
                className="bg-[#F7F8F9]"
                style={{ borderBottom: "1px solid rgba(28, 51, 84, 0.06)" }}
              >
                <th className={HEADER_STYLE}>Name</th>
                <th className={HEADER_STYLE}>Critical</th>
                <th className={HEADER_STYLE}>Major</th>
                <th className={HEADER_STYLE}>Minor</th>
                <th className={HEADER_STYLE}>Model</th>
                <th className={HEADER_STYLE}>Normalization</th>
                <th className={HEADER_STYLE}>Repeated errors</th>
                <th className={HEADER_STYLE}>Min Pass</th>
                <th className={HEADER_STYLE}>Max EPT</th>
                <th className={`${HEADER_STYLE} text-center`}>
                  <span className="sr-only">Actions</span>
                </th>
              </tr>
            </thead>

            <tbody>
              {frameworks.map((framework) => (
                <QualityFrameworkTableRow
                  key={framework.id}
                  framework={framework}
                  onSetDefault={() => onSetDefault?.(framework.id)}
                  onDuplicate={() => onDuplicate?.(framework.id)}
                  onEdit={() => onEdit?.(framework.id)}
                  onDelete={() => onDelete?.(framework.id)}
                />
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
    </TooltipProvider>
  );
}

function QualityFrameworkTableRow({
  framework,
  onSetDefault,
  onDuplicate,
  onEdit,
  onDelete,
}: {
  framework: Framework;
  onSetDefault?: () => void;
  onDuplicate?: () => void;
  onEdit?: () => void;
  onDelete?: () => void;
}) {
  const severityWeights = framework.severity_weights ?? {};
  const critical = severityWeights.critical ?? (framework as any).critical ?? "—";
  const major = severityWeights.major ?? (framework as any).major ?? "—";
  const minor = severityWeights.minor ?? (framework as any).minor ?? "—";
  const minPass =
    framework.thresholds?.minPass ??
    framework.pass_threshold ??
    (framework as any).pass_threshold;
  const maxEpt =
    framework.thresholds?.maxEPT ??
    framework.max_ept ??
    (framework as any).max_ept;
  const isDefault = framework.isDefault ?? framework.is_default ?? false;
  const modelLabel = framework.model ?? framework.scoring_model ?? "Percentage";
  const normalizationLabel =
    framework.normalization ?? framework.normalization_type ?? "Per 1,000 words";
  const repeatedPolicy =
    framework.repeated_error_severity_policy === "original"
      ? "Original severity"
      : "Neutral";

  return (
    <tr className="group border-b border-[rgba(8,31,64,0.06)] bg-white transition-colors hover:bg-[#F2FAF7] last:border-b-0">
      <td className={`${CELL_STYLE} font-medium`}>
        <span className="block max-w-full break-words pr-2 lg:pr-4" title={framework.name}>
          {framework.name}
        </span>
      </td>

      <td className={CELL_STYLE}>
        <span className="block whitespace-nowrap">{String(critical)}</span>
      </td>

      <td className={CELL_STYLE}>
        <span className="block whitespace-nowrap">{String(major)}</span>
      </td>

      <td className={CELL_STYLE}>
        <span className="block whitespace-nowrap">{String(minor)}</span>
      </td>

      <td className={CELL_STYLE}>
        <span className="block max-w-full break-words pr-2 lg:pr-4" title={modelLabel}>
          {modelLabel}
        </span>
      </td>

      <td className={CELL_STYLE}>
        <span
          className="block max-w-full break-words text-[rgba(8,31,64,0.84)]"
          title={normalizationLabel}
        >
          {normalizationLabel}
        </span>
      </td>

      <td className={CELL_STYLE}>
        <span
          className="inline-flex max-w-full rounded-md bg-[#F2FAF7] px-2 py-1 text-[12px] font-medium leading-4 text-[#0F7B54]"
          title={repeatedPolicy}
        >
          {repeatedPolicy}
        </span>
      </td>

      <td className={CELL_STYLE}>
        <span className="block whitespace-nowrap">
          {minPass != null ? `${minPass}%` : "—"}
        </span>
      </td>

      <td className={CELL_STYLE}>
        <span className="block whitespace-nowrap">
          {maxEpt != null ? String(maxEpt) : "—"}
        </span>
      </td>

      <td className={`${CELL_STYLE} px-2 lg:px-4`}>
        <div className="flex items-center justify-center gap-1">
          <RowActionButton
            label="Delete"
            onClick={onDelete}
            icon={<Trash2 style={{ width: 15, height: 15 }} />}
          />
          <RowActionButton
            label="Duplicate"
            onClick={onDuplicate}
            className="text-[#394C66]"
            icon={<Copy style={{ width: 15, height: 15 }} />}
          />
          <RowActionButton
            label="Edit"
            onClick={onEdit}
            icon={<Pencil style={{ width: 15, height: 15 }} />}
          />
          <RowActionButton
            label={isDefault ? "Default framework" : "Set as default"}
            onClick={onSetDefault}
            className={isDefault ? "text-[#081F40]" : "text-[#394C66]"}
            icon={
              <Star
                style={{
                  width: 15,
                  height: 15,
                  color: "currentColor",
                  fill: isDefault ? "currentColor" : "none",
                }}
              />
            }
          />
        </div>
      </td>
    </tr>
  );
}

function RowActionButton({
  label,
  icon,
  onClick,
  className,
}: {
  label: string;
  icon: React.ReactNode;
  onClick?: () => void;
  className?: string;
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          onClick={(event) => {
            event.stopPropagation();
            onClick?.();
          }}
          className={`flex h-7 w-7 items-center justify-center rounded-lg border border-transparent text-[#081F40] transition-all duration-150 hover:border-[rgba(52,64,84,0.12)] hover:bg-white hover:shadow-[0_1px_3px_rgba(0,0,0,0.08)] ${className ?? ""}`}
          style={{ cursor: "pointer" }}
          aria-label={label}
        >
          {icon}
        </button>
      </TooltipTrigger>
      <TooltipContent
        side="top"
        sideOffset={8}
        className="rounded-lg border-0 bg-[#262626] px-3 py-1.5 text-sm text-white shadow-md data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2"
      >
        {label}
        <TooltipArrow className="fill-[#262626]" />
      </TooltipContent>
    </Tooltip>
  );
}
