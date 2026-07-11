import Link from "next/link";
import { ArrowLeft } from "lucide-react";

export default function CompletedJobLoading() {
  return (
    <main className="flex min-h-screen flex-col bg-[#F3F4F8] px-8 pb-8 pt-0">
      <div className="flex flex-1 flex-col space-y-6">
        {/* Header skeleton */}
        <header className="-mx-8 flex items-center gap-4 rounded-none bg-white px-8 py-4">
          <Link
            href="/vendor/dashboard"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#F3F4F8] text-[#667085] transition-colors hover:bg-[#EAECEF] hover:text-[#344054]"
          >
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <div className="h-5 w-48 animate-pulse rounded bg-[#EAECEF]" />
          <div className="h-6 w-20 animate-pulse rounded-full bg-[#EAECEF]" />
          <div className="h-6 w-20 animate-pulse rounded-full bg-[#EAECEF]" />
        </header>

        {/* Stat cards skeleton */}
        <section className="flex gap-4">
          {[1, 2, 3, 4, 5].map((i) => (
            <div
              key={i}
              className="flex flex-1 flex-col rounded-lg border border-[#EAECEF] bg-white p-4"
            >
              <div className="h-8 w-12 animate-pulse rounded bg-[#EAECEF]" />
              <div className="mt-2 h-4 w-24 animate-pulse rounded bg-[#EAECEF]" />
            </div>
          ))}
        </section>

        {/* Segment list skeleton - full page list */}
        <section className="flex flex-1 flex-col space-y-2">
          {Array.from({ length: 20 }, (_, i) => i + 1).map((i) => (
            <div
              key={i}
              className="overflow-hidden rounded-lg bg-white"
            >
              <div className="flex flex-col gap-3 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="flex-1 space-y-2">
                  <div className="flex items-center gap-2">
                    <div className="h-4 w-24 animate-pulse rounded bg-[#EAECEF]" />
                    <div className="h-5 w-16 animate-pulse rounded-full bg-[#EAECEF]" />
                  </div>
                  <div className="h-4 w-full max-w-md animate-pulse rounded bg-[#EAECEF]" />
                </div>
                <div className="flex items-center gap-2">
                  <div className="h-6 w-16 animate-pulse rounded-full bg-[#EAECEF]" />
                  <div className="h-6 w-14 animate-pulse rounded-full bg-[#EAECEF]" />
                  <div className="h-6 w-14 animate-pulse rounded-full bg-[#EAECEF]" />
                  <div className="h-6 w-6 animate-pulse rounded-full bg-[#EAECEF]" />
                </div>
              </div>
            </div>
          ))}
        </section>
      </div>
    </main>
  );
}
