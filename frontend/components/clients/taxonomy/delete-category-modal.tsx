"use client";

import { X, AlertCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

interface DeleteCategoryModalProps {
  isOpen: boolean;
  onClose: () => void;
  onConfirm: () => void;
  categoryName: string;
  subcategoryNames: string[];
}

export function DeleteCategoryModal({
  isOpen,
  onClose,
  onConfirm,
  categoryName,
  subcategoryNames,
}: DeleteCategoryModalProps) {
  const subCount = subcategoryNames.length;

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        hideClose
        className="w-[480px] max-w-[480px] overflow-hidden rounded-[14px] p-0 gap-0"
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
            Delete category &ldquo;{categoryName}&rdquo;?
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

        <div className="space-y-3 px-5 py-5">
          <p
            className="text-[13px] leading-[20px]"
            style={{ color: "rgba(8, 31, 64, 0.8)", fontFamily: "Inter, sans-serif" }}
          >
            This category will no longer be available when reviewers tag new errors.
          </p>
          <p
            className="text-[13px] leading-[20px]"
            style={{ color: "rgba(8, 31, 64, 0.8)", fontFamily: "Inter, sans-serif" }}
          >
            Existing errors that already use{" "}
            <span className="font-semibold" style={{ color: "#081F40" }}>
              &ldquo;{categoryName}&rdquo;
            </span>{" "}
            will continue to display correctly — historical reports are not affected.
          </p>

          {subCount > 0 && (
            <div
              className="flex gap-2 rounded-[8px] px-3 py-2.5"
              style={{
                background: "#FFFAEB",
                border: "1px solid #FEDF89",
              }}
            >
              <AlertCircle
                className="mt-0.5 h-4 w-4 shrink-0"
                style={{ color: "#DC6803" }}
                strokeWidth={1.75}
              />
              <p
                className="text-[12.5px] leading-[18px]"
                style={{ color: "#7A2E0E", fontFamily: "Inter, sans-serif" }}
              >
                Its{" "}
                <span className="font-semibold">
                  {subCount} {subCount === 1 ? "subcategory" : "subcategories"}
                </span>{" "}
                will also be removed: {subcategoryNames.join(", ")}.
              </p>
            </div>
          )}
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
            type="button"
            onClick={() => {
              onConfirm();
              onClose();
            }}
            className="h-[34px] rounded-[8px] border-0 bg-[#F23D40] px-[14px] py-2 text-white hover:bg-[#d93537]"
            style={{
              fontFamily: "Inter, sans-serif",
              fontSize: 13,
              fontWeight: 500,
              letterSpacing: "0.5px",
            }}
          >
            Delete category
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
