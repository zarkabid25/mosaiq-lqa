"use client"

import { Skeleton } from "@/components/ui/skeleton"

export function JobCreationLoadingShell() {
    return (
        <div className="flex h-screen flex-col bg-[#fcfcfd]">
            <div className="flex flex-1 flex-col overflow-hidden bg-white rounded-tr-[16px] rounded-b-[16px]">
                <header className="flex shrink-0 items-center gap-[13px] border-b border-[rgba(8,31,64,0.06)] bg-white p-[20px] rounded-tr-[16px]">
                    <Skeleton className="h-7 w-7 rounded-full" />
                    <Skeleton className="h-5 w-28 rounded-md" />
                </header>

                <div className="flex flex-1 flex-col items-center overflow-y-auto bg-white pt-[24px] rounded-b-[16px]">
                    <div className="flex flex-col items-start gap-[12px]">
                        <div className="flex items-center justify-center px-[4px]">
                            <Skeleton className="h-4 w-24 rounded-md" />
                        </div>
                        <div className="flex w-[600px] flex-col items-center justify-center gap-[14px] rounded-[16px] border border-dashed border-[rgba(8,31,64,0.08)] bg-[#fafbfb] px-[10px] py-[16px]">
                            <Skeleton className="h-[18px] w-[18px] rounded-md" />
                            <Skeleton className="h-3 w-48 rounded-md" />
                            <Skeleton className="h-3 w-72 rounded-md" />
                        </div>
                    </div>
                </div>
            </div>
        </div>
    )
}
