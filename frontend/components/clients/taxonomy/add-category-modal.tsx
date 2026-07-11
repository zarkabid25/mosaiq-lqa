"use client";

import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

interface AddCategoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSubmit: (data: { name: string; subcategories: string[] }) => void;
  existingCategoryNames: string[];
}

export function AddCategoryModal({
  isOpen,
  onClose,
  onSubmit,
  existingCategoryNames,
}: AddCategoryModalProps) {
  const [name, setName] = useState("");
  const [subcategories, setSubcategories] = useState<string[]>([]);
  const [draftSub, setDraftSub] = useState("");
  const subInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (isOpen) {
      setName("");
      setSubcategories([]);
      setDraftSub("");
    }
  }, [isOpen]);

  const trimmedName = name.trim();
  const nameTaken = existingCategoryNames.some(
    (n) => n.toLowerCase() === trimmedName.toLowerCase(),
  );
  const canSubmit = trimmedName.length > 0 && !nameTaken;

  const commitDraftSub = () => {
    const value = draftSub.trim();
    if (!value) return;
    if (subcategories.some((s) => s.toLowerCase() === value.toLowerCase())) {
      setDraftSub("");
      return;
    }
    setSubcategories((prev) => [...prev, value]);
    setDraftSub("");
  };

  const handleSubKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commitDraftSub();
    } else if (e.key === "Backspace" && draftSub === "" && subcategories.length > 0) {
      e.preventDefault();
      setSubcategories((prev) => prev.slice(0, -1));
    }
  };

  const removeChip = (value: string) => {
    setSubcategories((prev) => prev.filter((s) => s !== value));
  };

  const handleSubmit = () => {
    if (!canSubmit) return;
    const pending = draftSub.trim();
    const finalSubs = pending && !subcategories.some((s) => s.toLowerCase() === pending.toLowerCase())
      ? [...subcategories, pending]
      : subcategories;
    onSubmit({ name: trimmedName, subcategories: finalSubs });
  };

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        hideClose
        className="w-[440px] max-w-[440px] overflow-hidden rounded-[14px] p-0 gap-0"
        style={{
          background: "#FFFFFF",
          border: "1px solid #ECECEE",
          boxShadow:
            "0px 3px 6px 0px rgba(0, 0, 0, 0.04), 0px 10px 10px 0px rgba(0, 0, 0, 0.04), 0px 23px 14px 0px rgba(0, 0, 0, 0.02), 0px 41px 16px 0px rgba(0, 0, 0, 0.01)",
        }}
      >
        <DialogHeader className="relative flex h-[50px] flex-row items-center border-b border-[#F0F2F4] px-5 py-0">
          <DialogTitle
            className="flex-1 pr-8 text-left text-[15px] font-semibold"
            style={{ color: "#081F40", fontFamily: "Inter, sans-serif" }}
          >
            Add category
          </DialogTitle>
          <button
            type="button"
            onClick={onClose}
            className="absolute right-5 top-1/2 flex -translate-y-1/2 items-center justify-center text-[#384A65] hover:text-[#081F40]"
            aria-label="Close"
          >
            <X className="h-5 w-5" strokeWidth={1.5} />
          </button>
        </DialogHeader>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSubmit();
          }}
          className="flex flex-col"
        >
          <div className="space-y-5 px-5 py-5">
            <div className="space-y-[6px]">
              <Label
                htmlFor="taxonomy-category-name"
                className="text-[12px] font-medium"
                style={{
                  color: "#526279",
                  fontFamily: "Inter, sans-serif",
                  lineHeight: "15px",
                  letterSpacing: "0.14px",
                }}
              >
                Category name*
              </Label>
              <Input
                id="taxonomy-category-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Regulatory"
                autoFocus
                className="h-9 rounded-[6px] border-[#ECECEE] px-[10px] placeholder:text-[#818D9D] focus:border-[#1FAA73] focus:ring-2 focus:ring-[#1FAA73]/20"
                style={{
                  fontFamily: "Inter, sans-serif",
                  fontSize: 13,
                  lineHeight: "16px",
                  letterSpacing: "0.14px",
                }}
              />
              {nameTaken && (
                <p className="text-[12px]" style={{ color: "#D92D20" }}>
                  A category with this name already exists.
                </p>
              )}
            </div>

            <div className="space-y-[6px]">
              <Label
                className="text-[12px] font-medium"
                style={{
                  color: "#526279",
                  fontFamily: "Inter, sans-serif",
                  lineHeight: "15px",
                  letterSpacing: "0.14px",
                }}
              >
                Subcategories
              </Label>
              <div
                role="button"
                tabIndex={-1}
                onClick={() => subInputRef.current?.focus()}
                className="flex min-h-9 flex-wrap items-center gap-[6px] rounded-[6px] border border-[#ECECEE] px-[8px] py-[6px] focus-within:border-[#1FAA73] focus-within:ring-2 focus-within:ring-[#1FAA73]/20"
                style={{ background: "#FFFFFF" }}
              >
                {subcategories.map((sub) => (
                  <span
                    key={sub}
                    className="inline-flex items-center gap-1 rounded-full bg-[#F1F5F4] px-[10px] py-[3px]"
                    style={{
                      fontFamily: "Inter, sans-serif",
                      fontSize: 12,
                      color: "#081F40",
                    }}
                  >
                    {sub}
                    <button
                      type="button"
                      onClick={() => removeChip(sub)}
                      className="ml-0.5 inline-flex h-4 w-4 items-center justify-center text-[#526279] hover:text-[#081F40]"
                      aria-label={`Remove ${sub}`}
                    >
                      <X className="h-3 w-3" strokeWidth={2} />
                    </button>
                  </span>
                ))}
                <input
                  ref={subInputRef}
                  value={draftSub}
                  onChange={(e) => setDraftSub(e.target.value)}
                  onKeyDown={handleSubKeyDown}
                  onBlur={commitDraftSub}
                  placeholder={subcategories.length === 0 ? "Type and press Enter" : ""}
                  className="min-w-[80px] flex-1 bg-transparent outline-none placeholder:text-[#818D9D]"
                  style={{
                    fontFamily: "Inter, sans-serif",
                    fontSize: 13,
                    color: "#081F40",
                  }}
                />
              </div>
              <p
                className="text-[11px]"
                style={{ color: "#818D9D", fontFamily: "Inter, sans-serif" }}
              >
                Add as many as you like — press Enter after each. Optional, you can also add them later.
              </p>
            </div>
          </div>

          <div className="flex h-[56px] items-center justify-end gap-3 border-t border-[#F0F2F4] px-5">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              className="h-[34px] rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] py-[10px] text-[#384A65] shadow-none hover:bg-[#FAFBFB]"
              style={{
                fontFamily: "Inter, sans-serif",
                fontSize: 13,
                fontWeight: 500,
                letterSpacing: "0.5px",
              }}
            >
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={!canSubmit}
              className="h-[34px] rounded-[8px] border-0 bg-[#1FAA73] px-[14px] py-2 text-white hover:bg-[#1a9466] disabled:opacity-50"
              style={{
                fontFamily: "Inter, sans-serif",
                fontSize: 13,
                fontWeight: 500,
                letterSpacing: "0.5px",
              }}
            >
              Add category
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
