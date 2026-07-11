"use client";

import { useEffect, useState } from "react";
import { SegmentContentLeftProps } from "@/types";
import { Pencil } from "lucide-react";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { diffWords as jsDiffWords } from "diff";

type DiffToken = { type: "same" | "ins" | "del"; word: string };

function diffWords(oldStr: string, newStr: string): DiffToken[] {
  const safeOld = oldStr || "";
  const safeNew = newStr || "";
  const parts = jsDiffWords(safeOld, safeNew);
  const tokens: DiffToken[] = [];

  for (const part of parts) {
    const words = part.value.match(/\S+/g) ?? [];
    const type: DiffToken["type"] = part.added
      ? "ins"
      : part.removed
        ? "del"
        : "same";

    for (const word of words) {
      tokens.push({ type, word });
    }
  }

  return tokens;
}

export function SegmentContentLeft({
  source,
  target,
  editedTarget,
  roleName,
  onEditedTargetChange,
  targetState = "clean",
  allowEdit = true,
  isTracking = false,
  onToggleTracking,
  onKeepTarget,
}: SegmentContentLeftProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [content, setContent] = useState(editedTarget);
  const [optimisticSavedContent, setOptimisticSavedContent] = useState<
    string | null
  >(null);

  useEffect(() => {
    if (!isEditing && optimisticSavedContent == null) {
      setContent(editedTarget);
    }
  }, [editedTarget, isEditing, optimisticSavedContent]);

  useEffect(() => {
    if (
      optimisticSavedContent !== null &&
      editedTarget === optimisticSavedContent
    ) {
      setOptimisticSavedContent(null);
    }
  }, [editedTarget, optimisticSavedContent]);

  const canEdit = allowEdit && targetState !== "cancelled";
  const showDirtyActions = targetState === "dirty" && canEdit;

  const statusBadge = (() => {
    if (targetState === "dirty") return "Needs Update";
    if (targetState === "cancelled") return "Original Kept";
    return "";
  })();

  const cardClass = (() => {
    if (targetState === "dirty") return "border-[#E0A830] bg-[#FFF8F0]";
    if (targetState === "cancelled") return "border-[#E8C4C4] bg-[#FEF3F3]";
    return "border-[#C8EDE0] bg-[#E8F7F0]";
  })();

  // For translator role, show "Target" instead of "Original target"
  const targetLabel = roleName === "translator" ? "Target" : "Original target";

  const handleEditClick = () => {
    if (!canEdit) return;
    setContent(editedTarget);
    setIsEditing(true);
  };

  const handleCancel = () => {
    setContent(editedTarget);
    setIsEditing(false);
  };

  const handleSave = () => {
    if (onEditedTargetChange && content !== editedTarget) {
      setOptimisticSavedContent(content);
      onEditedTargetChange(content);
    }
    setIsEditing(false);
  };

  const handleKeep = () => {
    if (!onKeepTarget) return;
    setOptimisticSavedContent(target);
    onKeepTarget();
  };

  const resolvedEditedTarget = optimisticSavedContent ?? content;
  const showDiff = isTracking && !isEditing && resolvedEditedTarget !== target;

  return (
    <div className="motion-fade-in flex flex-col gap-7 rounded-lg bg-white p-5">
      <div className="flex flex-col gap-2" data-motion-item>
        <label className="px-0.5 text-sm font-medium text-[#081F40]">
          Source
        </label>
        <div className="rounded-[14px] border border-[#081F400A] bg-[#081F4005] px-5 py-4 text-[15px] leading-[25px] text-[#081F40BF]">
          {source}
        </div>
      </div>

      <div className="flex flex-col gap-2" data-motion-item>
        <label className="px-0.5 text-sm font-medium text-[#081F40]">
          {targetLabel}
        </label>
        <div className="rounded-[14px] border border-[#081F400A] bg-[#081F4005] px-5 py-4 text-[15px] leading-[25px] text-[#081F40BF]">
          {target}
        </div>
      </div>

      <div className="flex flex-col gap-2" data-motion-item>
        <div className="flex items-center justify-between px-0.5">
          <label className="text-sm font-medium text-[#081F40]">
            Edited target
          </label>
          <div className="flex items-center gap-5">
            <div className="flex items-center gap-2">
              <Switch
                checked={isTracking}
                onCheckedChange={onToggleTracking}
                className="h-[17px] w-[31px] border-none shadow-none data-[state=unchecked]:bg-[#E5E5E5] [&>span]:h-3 [&>span]:w-3 [&>span]:translate-x-[3px] [&>span]:data-[state=checked]:translate-x-[16px]"
                id="track-changes"
              />
              <label
                htmlFor="track-changes"
                className="cursor-pointer pb-0.5 text-[13px] font-medium text-[#081F40]/70 select-none"
              >
                Track
              </label>
            </div>
            {!isEditing && !showDirtyActions && canEdit && (
              <button
                onClick={handleEditClick}
                className="flex w-fit items-center gap-1.5 rounded-md border border-[#081F40]/3 bg-[#F7F8F9] px-2.5 py-1 text-sm font-medium text-[#081F40]/80 transition-colors hover:bg-gray-100"
                title="Edit updated target"
              >
                <Pencil className="h-3.5 w-3.5 text-[#081F40]/70" />
                <span>Edit</span>
              </button>
            )}
            {showDirtyActions && !isEditing && (
              <div className="flex items-center gap-2">
                <button
                  onClick={handleEditClick}
                  className="flex w-fit items-center gap-1.5 rounded-md border border-[#081F40]/3 bg-[#F7F8F9] px-2.5 py-1 text-sm font-medium text-[#081F40]/80 transition-colors hover:bg-gray-100"
                  title="Update target text"
                >
                  <Pencil className="h-3.5 w-3.5 text-[#081F40]/70" />
                  <span>Update</span>
                </button>
                <button
                  onClick={handleKeep}
                  className="flex w-fit items-center rounded-md border border-[#081F40]/6 bg-white px-2.5 py-1 text-sm font-medium text-[#081F40]/80 transition-colors hover:bg-gray-50"
                  title="Keep original target"
                >
                  Keep
                </button>
              </div>
            )}
          </div>
        </div>
        <div
          className={`relative overflow-hidden rounded-[14px] border px-5 py-4 text-[15px] leading-[25px] text-[#081F40BF] ${cardClass}`}
        >
          {isEditing ? (
            <Textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              className="min-h-[120px] w-full resize-none rounded-[12px] border-[#081F400A] bg-white px-4 py-3 text-[15px] leading-[25px] text-[#081F40BF] focus-visible:ring-1 focus-visible:ring-[#081F40]/10"
              autoFocus
            />
          ) : (
            <div className="max-w-full [overflow-wrap:anywhere] break-words whitespace-pre-wrap">
              {showDiff
                ? diffWords(target, resolvedEditedTarget).map((token, idx) => {
                    if (token.type === "same") {
                      return <span key={idx}>{token.word} </span>;
                    }
                    if (token.type === "del") {
                      return (
                        <del
                          key={idx}
                          className="mr-1 inline rounded bg-red-100 px-1 break-words text-red-700 line-through"
                        >
                          {token.word}
                        </del>
                      );
                    }
                    return (
                      <ins
                        key={idx}
                        className="mr-1 inline rounded bg-green-100 px-1 break-words text-green-700 no-underline"
                      >
                        {token.word}
                      </ins>
                    );
                  })
                : resolvedEditedTarget}
            </div>
          )}
        </div>
        {isEditing && (
          <div className="flex items-center justify-end gap-3 px-0.5">
            <button
              onClick={handleCancel}
              className="flex h-[34px] items-center rounded-lg border border-[#081F4012] bg-white px-3.5 text-[13px] font-medium tracking-[0.03em] text-[#081F40CC] transition-colors hover:bg-gray-50"
            >
              Cancel
            </button>
            <button
              onClick={handleSave}
              className="flex h-[34px] items-center rounded-lg bg-[#1FAA73] px-3.5 text-[13px] font-medium tracking-[0.03em] text-white transition-colors hover:bg-[#1d9f6a]"
            >
              Save
            </button>
          </div>
        )}
        {statusBadge && (
          <div className="flex items-center gap-2 px-0.5 text-[12px] font-medium text-[#081F40B2]">
            <span>{statusBadge}</span>
          </div>
        )}
      </div>
    </div>
  );
}
