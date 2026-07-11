"use client";

import { cn } from "@/lib/utils";

interface SectionShellProps {
  title: string;
  helper?: string;
  trailing?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export function SectionShell({ title, helper, trailing, children, className }: SectionShellProps) {
  return (
    <section
      className={cn(
        "w-[690px] overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none",
        className,
      )}
    >
      <div className="flex items-start justify-between gap-4 border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
        <div className="flex flex-col gap-[6px]">
          <h3 className="text-[13px] font-semibold leading-none text-[#081f40]">{title}</h3>
          {helper && (
            <p className="text-[12px] leading-none text-[#526279]">{helper}</p>
          )}
        </div>
        {trailing && <div className="shrink-0">{trailing}</div>}
      </div>
      <div className="p-[16px]">{children}</div>
    </section>
  );
}
