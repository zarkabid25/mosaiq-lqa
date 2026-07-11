"use client";

import { useMemo, useState } from "react";
import { Pencil } from "lucide-react";
import { ErrorAction, ErrorCardProps, ErrorData } from "@/types";
import { ErrorStatusBadge } from "./error-status-badge";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import {
  categoryFromValue,
  categoryLabelFromValue,
  optionValue,
  withSelected,
} from "@/lib/taxonomy-options";

const SEVERITY_OPTIONS = [
  { value: "neutral", label: "Neutral" },
  { value: "minor", label: "Minor" },
  { value: "major", label: "Major" },
  { value: "critical", label: "Critical" },
];

interface ErrorCardReviewer1Props extends ErrorCardProps {
  isAddMode?: boolean;
  onSaveNew?: (error: ErrorData) => void;
  onCancelNew?: () => void;
  onEditSave?: (updates: {
    category?: string;
    severity?: string;
    rationale?: string;
  }) => void;
  currentAction?: ErrorAction;
  isEdited?: boolean;
}

export function ErrorCardReviewer1({
  error,
  onDiscard,
  onKeep,
  onDelete,
  isAddMode = false,
  onSaveNew,
  onCancelNew,
  onEditSave,
  currentAction,
  isEdited,
  categoryOptions = [],
}: ErrorCardReviewer1Props) {
  const options = useMemo(
    () =>
      withSelected(categoryOptions, {
        category: error.category,
        subcategory: error.subcategory,
      }),
    [categoryOptions, error.category, error.subcategory]
  );
  const [isEditing, setIsEditing] = useState(isAddMode);
  const [category, setCategory] = useState(() =>
    error.category ? optionValue(error.category, error.subcategory) : ""
  );
  const [severity, setSeverity] = useState(() =>
    isAddMode ? "" : error.severity.toLowerCase()
  );
  const [rationale, setRationale] = useState(error.rationale);
  const isNewErrorComplete =
    category.trim().length > 0 &&
    severity.trim().length > 0 &&
    rationale.trim().length > 0;

  const getCurrentCategoryLabel = () =>
    categoryLabelFromValue(options, category, {
      category: error.category,
      subcategory: error.subcategory,
    });

  const getCategoryFromValue = (value: string) =>
    categoryFromValue(options, value);

  const handleCancel = () => {
    if (isAddMode && onCancelNew) {
      onCancelNew();
    } else {
      setCategory(
        error.category ? optionValue(error.category, error.subcategory) : ""
      );
      setSeverity(error.severity.toLowerCase());
      setRationale(error.rationale);
      setIsEditing(false);
    }
  };

  const handleSave = () => {
    if (isAddMode && !isNewErrorComplete) {
      return;
    }

    if (isAddMode && onSaveNew) {
      const { category: cat, subcategory: subcat } =
        getCategoryFromValue(category);
      const newError: ErrorData = {
        ...error,
        category: cat,
        subcategory: subcat,
        severity: (severity.charAt(0).toUpperCase() + severity.slice(1)) as
          | "Neutral"
          | "Minor"
          | "Major"
          | "Critical",
        rationale,
        isNew: true,
      };
      onSaveNew(newError);
    } else {
      // Notify parent of edits
      if (onEditSave) {
        const { category: cat, subcategory: subcat } =
          getCategoryFromValue(category);
        onEditSave({
          category: cat && subcat ? `${cat}/${subcat}` : undefined,
          severity: severity.charAt(0).toUpperCase() + severity.slice(1),
          rationale,
        });
      }
      setIsEditing(false);
    }
  };

  const statusLabel = (() => {
    if (error.isNew) return "Added";
    if (currentAction === "accept") return "Accepted";
    if (currentAction === "reject") return "Rejected";
    if (currentAction === "edited") return "Edited";
    if (isEdited) return "Edited";
    return "Pending";
  })();

  const borderClass = (() => {
    if (statusLabel === "Accepted") return "border-l-[#1FAA73]";
    if (statusLabel === "Rejected") return "border-l-[#C53F22]";
    if (statusLabel === "Edited") return "border-l-[#98A2B3]";
    if (statusLabel === "Added") return "border-l-[#1FAA73]";
    return "border-l-[#C07800]";
  })();

  return (
    <div
      className={`motion-fade-in overflow-hidden rounded-[10px] border border-l-4 border-[#081F4012] ${borderClass} bg-white shadow-[0px_1px_2px_rgba(8,31,64,0.02)]`}
    >
      <div className="flex items-center justify-between border-b border-[#081F400A] bg-[#081F4005] px-4 py-3">
        <div className="flex items-center gap-2">
          <span className="text-[13px] font-semibold tracking-tight text-[#081F40]">
            Error {error.id}
          </span>
        </div>
        <ErrorStatusBadge label={statusLabel} />
      </div>

      <div className="flex flex-col gap-5 p-4">
        <div className="flex items-center gap-4">
          <div className="flex w-[240px] flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Category / Subcategory
            </label>
            {isEditing ? (
              <Select value={category} onValueChange={setCategory}>
                <SelectTrigger className="h-auto w-full rounded-lg border-[#081F4012] bg-white px-2.5 py-2 text-[12px] font-medium text-[#081F40B2] hover:bg-white">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent className="max-h-[300px]">
                  {options.map((group) => (
                    <SelectGroup key={group.group}>
                      <SelectLabel className="text-[11px] font-semibold text-[#081F40]">
                        {group.group}
                      </SelectLabel>
                      {group.items.map((item) => (
                        <SelectItem
                          key={item.value}
                          value={item.value}
                          className="pl-6 text-[12px]"
                        >
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-2.5 py-2 text-[12px] font-medium text-[#081F40B2]">
                {getCurrentCategoryLabel()}
              </div>
            )}
          </div>
          <div className="flex w-[88px] flex-col gap-1.5">
            <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
              Severity
            </label>
            {isEditing ? (
              <Select value={severity} onValueChange={setSeverity}>
                <SelectTrigger className="h-auto w-full rounded-lg border-[#081F4012] bg-white px-2.5 py-2 text-[12px] font-medium text-[#081F40B2] hover:bg-white">
                  <SelectValue placeholder="Select" />
                </SelectTrigger>
                <SelectContent>
                  {SEVERITY_OPTIONS.map((option) => (
                    <SelectItem
                      key={option.value}
                      value={option.value}
                      className="text-[12px]"
                    >
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            ) : (
              <div className="rounded-lg border border-[#081F4012] bg-[#081F4005] px-2.5 py-2 text-[12px] font-medium text-[#081F40B2]">
                {error.severity}
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <label className="px-0.5 text-[12px] font-medium text-[#081F40B2]">
            Rationale
          </label>
          {isEditing ? (
            <Textarea
              value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              className="min-h-[80px] rounded-lg border-[#081F4012] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]"
            />
          ) : (
            <div className="rounded-lg border border-[#081F4012] px-3 py-2.5 text-[13px] leading-[20px] text-[#081F40BF]">
              {error.rationale}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3 pt-1">
          {isEditing ? (
            <>
              <button
                onClick={handleCancel}
                className="flex h-[34px] items-center rounded-lg border border-[#081F4012] bg-white px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-50"
              >
                Cancel
              </button>
              <button
                onClick={handleSave}
                disabled={isAddMode && !isNewErrorComplete}
                className="flex h-[34px] items-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a] disabled:cursor-not-allowed disabled:opacity-50"
              >
                Save
              </button>
            </>
          ) : error.isNew ? (
            <>
              <button
                onClick={onDelete}
                className="flex h-[34px] items-center rounded-lg border border-[#FF383C0F] bg-[#FF383C0F] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#C53F22] transition-colors hover:bg-red-100"
              >
                Delete
              </button>
              <button
                onClick={() => setIsEditing(true)}
                className="flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-100"
              >
                <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                Edit
              </button>
            </>
          ) : (
            <>
              <button
                onClick={() => setIsEditing(true)}
                className="flex h-[34px] items-center gap-2 rounded-lg border border-[#081F4008] bg-[#F7F8F9] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-100"
              >
                <Pencil className="h-3.5 w-3.5 text-[#081F40B2]" />
                Edit
              </button>
              <button
                onClick={onDiscard}
                disabled={currentAction === "reject"}
                className={`flex h-[34px] items-center rounded-lg border border-[#FF383C0F] bg-[#FF383C0F] px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#C53F22] transition-colors hover:bg-red-100 ${
                  currentAction === "reject"
                    ? "cursor-not-allowed opacity-50"
                    : ""
                }`}
                title="Discard error"
              >
                Discard
              </button>
              <button
                onClick={onKeep}
                disabled={currentAction === "accept"}
                className={`flex h-[34px] items-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a] ${
                  currentAction === "accept"
                    ? "cursor-not-allowed opacity-50"
                    : ""
                }`}
                title="Keep error"
              >
                Keep
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
