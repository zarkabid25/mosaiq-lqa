"use client"

import { Skeleton } from "@/components/ui/skeleton"

function TableRowSkeleton() {
  return (
    <tr className="h-[60px] border-t border-[#eaecef]">
      <td className="px-5 py-4">
        <Skeleton className="h-4 w-4 rounded-[4px]" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-4 w-52 rounded-md" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-6 w-20 rounded-full" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-4 w-40 rounded-md" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-6 w-24 rounded-full" />
      </td>
      <td className="px-5 py-4">
        <Skeleton className="h-6 w-24 rounded-full" />
      </td>
      <td className="px-4 py-4">
        <div className="flex justify-end">
          <Skeleton className="h-8 w-8 rounded-lg" />
        </div>
      </td>
    </tr>
  )
}

export function ProjectDetailLoadingShell() {
  return (
    <div className="flex min-h-full flex-col bg-white">
      <div className="border-b border-[rgba(8,31,64,0.06)] bg-white px-5 py-[14px]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-[13px]">
            <Skeleton className="mt-[2px] h-6 w-6 rounded-full" />

            <div className="flex flex-col gap-[6px] pt-[3px]">
              <Skeleton className="h-4 w-40 rounded-md" />
              <Skeleton className="h-3 w-52 rounded-md" />
            </div>
          </div>

          <Skeleton className="h-9 w-28 rounded-[8px]" />
        </div>
      </div>

      <main className="flex-1 overflow-auto bg-white">
        <section className="px-5 pt-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {Array.from({ length: 4 }).map((_, index) => (
              <div
                key={index}
                className="flex min-h-[84px] flex-col gap-4 rounded-[12px] border border-[rgba(8,31,64,0.04)] bg-[rgba(8,31,64,0.02)] px-[18px] py-[18px]"
              >
                <Skeleton className="h-3 w-24 rounded-md" />
                <Skeleton className="h-4 w-28 rounded-md" />
              </div>
            ))}
          </div>
        </section>

        <section className="flex flex-wrap items-center justify-between gap-3 px-6 pt-5">
          <div className="flex flex-1 flex-wrap items-center gap-2">
            <Skeleton className="h-9 min-w-[280px] flex-1 rounded-[8px] sm:max-w-[320px]" />
            <Skeleton className="h-[34px] w-[34px] rounded-[8px]" />
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <Skeleton className="h-9 w-36 rounded-[8px]" />
            <Skeleton className="h-9 w-28 rounded-[8px]" />
          </div>
        </section>

        <section className="px-5 py-4">
          <div className="overflow-hidden rounded-[12px] border border-[rgba(28,51,84,0.06)]">
            <div className="overflow-x-auto">
              <table className="min-w-[980px] w-full border-collapse">
                <thead>
                  <tr className="h-[39px] bg-[#f7f8f9]">
                    <th className="w-[48px] px-5 text-left">
                      <Skeleton className="h-4 w-4 rounded-[4px]" />
                    </th>
                    <th className="w-[34%] px-5 text-left">
                      <Skeleton className="h-3 w-12 rounded-md" />
                    </th>
                    <th className="w-[18%] px-5 text-left">
                      <Skeleton className="h-3 w-20 rounded-md" />
                    </th>
                    <th className="w-[24%] px-5 text-left">
                      <Skeleton className="h-3 w-24 rounded-md" />
                    </th>
                    <th className="w-[18%] px-5 text-left">
                      <Skeleton className="h-3 w-12 rounded-md" />
                    </th>
                    <th className="w-[12%] px-5 text-left">
                      <Skeleton className="h-3 w-12 rounded-md" />
                    </th>
                    <th className="w-[48px] px-4" />
                  </tr>
                </thead>

                <tbody>
                  {Array.from({ length: 10 }).map((_, index) => (
                    <TableRowSkeleton key={index} />
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="flex items-center justify-between px-3 py-4">
            <Skeleton className="h-4 w-40 rounded-md" />
            <div className="flex items-center gap-2">
              <Skeleton className="h-8 w-8 rounded-[8px]" />
              <Skeleton className="h-8 w-8 rounded-[8px]" />
              <Skeleton className="h-8 w-8 rounded-[8px]" />
              <Skeleton className="h-8 w-8 rounded-[8px]" />
            </div>
          </div>
        </section>
      </main>
    </div>
  )
}
