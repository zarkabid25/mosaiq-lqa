"use client"

import React, { useId } from "react"
import { RefreshCw, X } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog"

interface ConfirmationModalProps {
  isOpen: boolean
  onClose: () => void
  onConfirm: () => void
  title: string
  message: string
  confirmText?: string
  cancelText?: string
  variant?: "danger" | "warning" | "success"
  children?: React.ReactNode
}

const modalShadow =
  "0px 3px 6px 0px rgba(0, 0, 0, 0.04), 0px 10px 10px 0px rgba(0, 0, 0, 0.04), 0px 23px 14px 0px rgba(0, 0, 0, 0.02), 0px 41px 16px 0px rgba(0, 0, 0, 0.01), 0px 64px 18px 0px rgba(0, 0, 0, 0)"

export function ConfirmationModal({
  isOpen,
  onClose,
  onConfirm,
  title,
  message,
  confirmText = "Confirm",
  cancelText = "Cancel",
  variant = "danger",
  children,
}: ConfirmationModalProps) {
  const clipId = useId()

  const confirmClassName =
    variant === "danger"
      ? "bg-[#F23D40] hover:bg-[#F23D40]"
      : variant === "warning"
        ? "bg-[#F79009] hover:bg-[#F79009]"
        : "bg-[#12B76A] hover:bg-[#12B76A]"

  const renderIcon = () => {
    if (variant === "success") {
      return <RefreshCw className="h-[15px] w-[15px] text-[#12B76A]" strokeWidth={1.8} />
    }

    const iconFill = variant === "warning" ? "#FFFAEB" : "#FEE4E2"
    const iconStroke = variant === "warning" ? "#FEF0C7" : "#FEF3F2"
    const pathStroke = variant === "warning" ? "#DC6803" : "#D92D20"

    return (
      <svg
        className="h-[28.8px] w-[28.8px] shrink-0"
        viewBox="0 0 33 33"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <rect x="1.80078" y="1.7998" width="28.8" height="28.8" rx="14.4" fill={iconFill} />
        <rect x="1.80078" y="1.7998" width="28.8" height="28.8" rx="14.4" stroke={iconStroke} strokeWidth="3.6" />
        <g clipPath={`url(#${clipId})`}>
          <path
            d="M16.1992 13.8002V16.2002M16.1992 18.6002H16.2052M22.1992 16.2002C22.1992 19.5139 19.5129 22.2002 16.1992 22.2002C12.8855 22.2002 10.1992 19.5139 10.1992 16.2002C10.1992 12.8865 12.8855 10.2002 16.1992 10.2002C19.5129 10.2002 22.1992 12.8865 22.1992 16.2002Z"
            stroke={pathStroke}
            strokeWidth="1.2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
        <defs>
          <clipPath id={clipId}>
            <rect width="14.4" height="14.4" fill="white" transform="translate(9 9)" />
          </clipPath>
        </defs>
      </svg>
    )
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        hideClose
        className="w-[400px] max-w-[400px] overflow-hidden rounded-[14px] p-0 gap-0"
        style={{
          background: "#FFFFFF",
          border: "1px solid #ECECEE",
          boxShadow: modalShadow,
        }}
      >
        <DialogHeader className="flex h-[50px] flex-row items-center justify-between border-b border-[#F0F2F4] px-5 py-0">
          <div className="flex items-center gap-4">
            <div className="flex h-[28.8px] w-[28.8px] items-center justify-center rounded-full">
              {renderIcon()}
            </div>

            <DialogTitle
              className="text-[15px] font-semibold leading-none tracking-normal text-[#081F40]"
              style={{ fontFamily: "Inter, sans-serif" }}
            >
              {title}
            </DialogTitle>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="flex h-5 w-5 items-center justify-center text-[#081F40]"
            aria-label="Close"
          >
            <X className="h-5 w-5" strokeWidth={1.75} />
          </button>
        </DialogHeader>

        <div className="px-5 py-4">
          <div
            className="w-full text-[13px] text-[rgba(8,31,64,0.7)]"
            style={{ fontFamily: "Roboto, sans-serif", fontVariationSettings: "'wdth' 100" }}
          >
            <p className="mb-0 leading-[23px]">{message}</p>
            {children ? <div className="mt-3">{children}</div> : null}
          </div>
        </div>

        <div className="border-t border-[#F0F2F4]" />

        <div className="flex h-[56px] items-center justify-end gap-3 px-5">
          <Button
            variant="outline"
            onClick={onClose}
            className="h-[34px] rounded-[8px] border-[1.3px] border-[#F0F1F3] bg-[#FAFBFB] px-[14px] py-[10px] text-[13px] font-medium tracking-[0.5px] text-[#384A65] shadow-none hover:bg-[#FAFBFB]"
            style={{ fontFamily: "Inter, sans-serif" }}
          >
            {cancelText}
          </Button>
          <Button
            onClick={onConfirm}
            className={`h-[34px] rounded-[8px] border-0 px-[14px] py-2 text-[13px] font-medium tracking-[0.5px] text-white ${confirmClassName}`}
            style={{ fontFamily: "Inter, sans-serif" }}
          >
            {confirmText}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
