"use client";

import { Skeleton } from "@/components/ui/skeleton";

function ClientHeaderSkeleton() {
  return (
    <header className="w-full border-b border-[#E0E0E0] bg-white">
      <div className="flex h-[56px] items-center gap-3 pl-5">
        <Skeleton className="h-7 w-7 rounded-full" />
        <Skeleton className="h-5 w-28 rounded-md" />
      </div>
    </header>
  );
}

export function ClientDetailLoadingShell() {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <ClientHeaderSkeleton />

      <main className="flex-1 overflow-auto bg-white">
        <div className="flex flex-col gap-3 px-5 pb-6 pt-3">
          <section className="flex flex-row items-stretch gap-3">
            {Array.from({ length: 4 }).map((_, index) => (
              <div
                key={index}
                className="flex flex-1 flex-col gap-4 rounded-xl border p-[18px]"
                style={{
                  background: "rgba(8, 31, 64, 0.02)",
                  borderColor: "rgba(8, 31, 64, 0.04)",
                }}
              >
                <Skeleton className="h-3 w-20 rounded-full" />
                <Skeleton className="h-4 w-12 rounded-full" />
              </div>
            ))}
          </section>

          <section className="flex flex-col gap-4">
            <div
              className="flex items-end gap-3 border-b"
              style={{ borderBottomColor: "#ECECEE" }}
            >
              {["Users", "Projects", "Quality", "Resources"].map((_, index) => (
                <div key={index} className="flex h-[46px] items-end px-2 pb-2.5 pt-5">
                  <Skeleton
                    className={
                      index === 0 ? "h-4 w-12 rounded-full" : "h-4 w-16 rounded-full"
                    }
                  />
                </div>
              ))}
            </div>

            <div className="flex flex-col gap-4">
              <div className="flex flex-col gap-4 xl:flex-row xl:items-center xl:justify-between">
                <div
                  className="flex h-9 items-center overflow-hidden rounded-lg border bg-white"
                  style={{ borderColor: "#EAECEF" }}
                >
                  <div className="flex min-w-0 flex-1 items-center gap-2 px-3">
                    <Skeleton className="h-4 w-4 rounded-full" />
                    <Skeleton className="h-4 w-32 rounded-full" />
                  </div>
                  <div
                    className="flex h-full items-center border-l px-3"
                    style={{ borderColor: "#EAECEF" }}
                  >
                    <Skeleton className="h-4 w-14 rounded-full" />
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <Skeleton className="h-9 w-[72px] rounded-lg" />
                  <Skeleton className="h-9 w-24 rounded-lg" />
                </div>
              </div>

              <div className="rounded-[14px] border border-[#ECECEE] bg-white">
                <div className="border-b border-[#F0F2F4] px-5 py-4">
                  <div className="grid grid-cols-12 gap-3">
                    <Skeleton className="col-span-4 h-3 rounded-full" />
                    <Skeleton className="col-span-3 h-3 rounded-full" />
                    <Skeleton className="col-span-3 h-3 rounded-full" />
                    <Skeleton className="col-span-2 h-3 rounded-full" />
                  </div>
                </div>

                <div className="divide-y divide-[#F3F4F6]">
                  {Array.from({ length: 6 }).map((_, rowIndex) => (
                    <div key={rowIndex} className="grid grid-cols-12 gap-3 px-5 py-4">
                      <div className="col-span-4 flex items-center gap-3">
                        <Skeleton className="h-9 w-9 shrink-0 rounded-full" />
                        <div className="flex flex-1 flex-col gap-2">
                          <Skeleton className="h-4 w-32 rounded-full" />
                          <Skeleton className="h-3 w-44 rounded-full" />
                        </div>
                      </div>
                      <Skeleton className="col-span-3 self-center rounded-full h-4 w-28" />
                      <Skeleton className="col-span-3 self-center rounded-full h-4 w-24" />
                      <div className="col-span-2 flex items-center justify-end">
                        <Skeleton className="h-8 w-20 rounded-full" />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </section>
        </div>
      </main>
    </div>
  );
}
