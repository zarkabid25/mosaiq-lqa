import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { TableSkeleton } from "@/components/projects/enhanced-table/table-skeleton";

function HeaderBarSkeleton({
  showAction = false,
  compact = false,
}: {
  showAction?: boolean;
  compact?: boolean;
}) {
  return (
    <div
      className="flex items-center justify-between gap-4 border-b border-[rgba(8,31,64,0.06)] bg-white px-5"
      style={{ height: compact ? 52 : 56 }}
    >
      <Skeleton className="h-5 w-28 rounded-md" />
      <div className="flex items-center gap-3">
        <Skeleton className="h-9 w-[320px] rounded-lg" />
        {showAction ? <Skeleton className="h-9 w-32 rounded-lg" /> : null}
      </div>
    </div>
  );
}

function StatsGridSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div className="flex gap-3">
      {Array.from({ length: count }).map((_, index) => (
        <div
          key={index}
          className="flex-1 rounded-[12px] border border-[rgba(8,31,64,0.04)] bg-[rgba(8,31,64,0.02)] px-[18px] py-[17px]"
        >
          <Skeleton className="h-3 w-20 rounded-md" />
          <Skeleton className="mt-4 h-5 w-24 rounded-md" />
        </div>
      ))}
    </div>
  );
}

function SimpleTableCardSkeleton({
  columns = 5,
  rows = 6,
}: {
  columns?: number;
  rows?: number;
}) {
  return (
    <Card className="overflow-hidden border-[rgba(28,51,84,0.06)] shadow-none">
      <div className="border-b border-[rgba(28,51,84,0.06)] bg-[#F7F8F9] px-5 py-3">
        <div
          className="grid gap-4"
          style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
        >
          {Array.from({ length: columns }).map((_, index) => (
            <Skeleton key={index} className="h-4 w-20 rounded-md" />
          ))}
        </div>
      </div>
      <div className="space-y-0">
        {Array.from({ length: rows }).map((_, rowIndex) => (
          <div
            key={rowIndex}
            className="grid items-center gap-4 border-b border-[rgba(28,51,84,0.06)] px-5 py-4 last:border-b-0"
            style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
          >
            {Array.from({ length: columns }).map((__, columnIndex) => (
              <Skeleton
                key={columnIndex}
                className={`h-4 rounded-md ${
                  columnIndex === columns - 1 ? "w-16" : columnIndex === 0 ? "w-24" : "w-full"
                }`}
              />
            ))}
          </div>
        ))}
      </div>
    </Card>
  );
}

export function ProjectsPageSkeleton() {
  return (
    <>
      <HeaderBarSkeleton showAction />
      <main className="flex-1 bg-white p-0">
        <TableSkeleton rows={8} columns={5} />
      </main>
    </>
  );
}

export function ClientsPageSkeleton() {
  return (
    <>
      <HeaderBarSkeleton showAction />
      <main className="flex-1 bg-white p-6">
        <SimpleTableCardSkeleton columns={6} rows={7} />
      </main>
    </>
  );
}

export function JobsQueuePageSkeleton() {
  return (
    <div className="flex min-h-screen w-full flex-col bg-white">
      <HeaderBarSkeleton compact />
      <main className="flex-1 px-5 py-4">
        <JobsQueueTableSkeleton />
      </main>
    </div>
  );
}

export function JobsQueueTableSkeleton() {
  return (
    <div className="overflow-hidden rounded-xl border border-[#f1f3f5] bg-white">
      <div className="grid grid-cols-[128px_200px_minmax(0,1fr)_232px_160px_160px_140px] items-center gap-4 border-b border-[#f1f3f5] bg-[rgba(247,248,249,0.6)] px-5 py-3">
        {Array.from({ length: 7 }).map((_, index) => (
          <Skeleton key={index} className="h-4 w-20 rounded-md" />
        ))}
      </div>
      {Array.from({ length: 6 }).map((_, rowIndex) => (
        <div
          key={rowIndex}
          className="grid grid-cols-[128px_200px_minmax(0,1fr)_232px_160px_160px_140px] items-center gap-4 border-b border-[#f1f3f5] px-5 py-4 last:border-b-0"
        >
          <Skeleton className="h-4 w-16 rounded-md" />
          <Skeleton className="h-6 w-24 rounded-full" />
          <Skeleton className="h-4 w-3/4 rounded-md" />
          <Skeleton className="h-4 w-32 rounded-md" />
          <Skeleton className="h-6 w-20 rounded-full" />
          <Skeleton className="h-4 w-16 rounded-md" />
          <div className="flex items-center gap-2">
            <Skeleton className="h-8 w-8 rounded-md" />
            <Skeleton className="h-8 w-8 rounded-md" />
          </div>
        </div>
      ))}
    </div>
  );
}

export function UsersPageSkeleton() {
  return (
    <div className="flex h-screen bg-white">
      <div className="flex flex-1 flex-col">
        <main className="flex-1 p-6">
          <SimpleTableCardSkeleton columns={6} rows={7} />
        </main>
      </div>
    </div>
  );
}

export function ClientUsersPageSkeleton() {
  return (
    <div className="flex-1 overflow-auto p-6">
      <div className="mx-auto max-w-7xl">
        <SimpleTableCardSkeleton columns={6} rows={6} />
      </div>
    </div>
  );
}

export function AdministrationProvidersSkeleton() {
  return <SimpleTableCardSkeleton columns={3} rows={5} />;
}

export function AdministrationPageSkeleton() {
  return (
    <main className="flex-1 bg-white p-6">
      <div className="w-full">
        <div className="mb-6 flex gap-6 border-b border-[rgba(28,51,84,0.08)]">
          <div className="border-b-2 border-[#00ab7d] pb-3">
            <Skeleton className="h-4 w-28 rounded-md" />
          </div>
        </div>
        <AdministrationProvidersSkeleton />
      </div>
    </main>
  );
}

export function ResourcesPageSkeleton() {
  return (
    <main className="flex-1 overflow-auto bg-white">
      <div className="border-b border-[rgba(8,31,64,0.06)] px-5 py-[10px]">
        <div className="flex items-start gap-[13px]">
          <Skeleton className="mt-0.5 h-6 w-6 rounded-full" />
          <div>
            <Skeleton className="h-5 w-20 rounded-md" />
            <Skeleton className="mt-2 h-4 w-48 rounded-md" />
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-2 pb-6 pt-2">
        <section className="px-5 pt-[10px]">
          <StatsGridSkeleton />
        </section>

        <section className="border-b border-[#ECECEE] pl-8">
          <div className="flex items-end gap-4 py-2">
            {Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-10 w-20 rounded-md" />
            ))}
          </div>
        </section>

        <section className="px-5 pt-2">
          <SimpleTableCardSkeleton columns={5} rows={5} />
        </section>
      </div>
    </main>
  );
}

export function QualityPageSkeleton() {
  return (
    <main className="flex-1 bg-white p-6">
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <Skeleton className="h-8 w-52 rounded-md" />
          <Skeleton className="h-9 w-36 rounded-lg" />
        </div>

        <QualityContentSkeleton />
      </div>
    </main>
  );
}

export function QualityContentSkeleton() {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
      <div className="md:col-span-9">
        <SimpleTableCardSkeleton columns={5} rows={6} />
      </div>
      <div className="space-y-3 rounded-xl border border-[rgba(28,51,84,0.06)] bg-white p-5 md:col-span-3">
        <Skeleton className="h-5 w-32 rounded-md" />
        <Skeleton className="h-4 w-full rounded-md" />
        <Skeleton className="h-4 w-5/6 rounded-md" />
        <Skeleton className="h-40 w-full rounded-xl" />
        <Skeleton className="h-10 w-full rounded-lg" />
      </div>
    </div>
  );
}

export function QualityFrameworkEditorSkeleton() {
  return (
    <main className="flex min-h-0 flex-1 flex-col bg-white">
      <header className="flex h-14 items-center border-b border-[rgba(8,31,64,0.06)] px-5 py-2.5">
        <div className="flex items-center gap-[13px]">
          <Skeleton className="h-8 w-8 rounded-full" />
          <Skeleton className="h-5 w-48 rounded-md" />
        </div>
      </header>

      <div className="flex min-h-0 flex-1 overflow-hidden">
        <div className="flex flex-1 flex-col gap-6 overflow-hidden p-5">
          {Array.from({ length: 3 }).map((_, sectionIndex) => (
            <div
              key={sectionIndex}
              className="max-w-[690px] overflow-hidden rounded-[10px] border border-[#f0f2f4] bg-white"
            >
              <div className="flex items-center border-b border-[rgba(8,31,64,0.05)] bg-[rgba(8,31,64,0.02)] px-4 py-3.5">
                <Skeleton className="h-4 w-32 rounded-md" />
              </div>
              <div className="space-y-5 p-5">
                {sectionIndex === 0 ? (
                  <>
                    <div className="max-w-[315px] space-y-2">
                      <Skeleton className="h-4 w-16 rounded-md" />
                      <Skeleton className="h-9 w-full rounded-[6px]" />
                    </div>
                    <div className="space-y-2">
                      <Skeleton className="h-4 w-24 rounded-md" />
                      <Skeleton className="h-[72px] w-full rounded-[6px]" />
                    </div>
                    <div className="flex items-center gap-2">
                      <Skeleton className="h-4 w-4 rounded-[4px]" />
                      <Skeleton className="h-4 w-44 rounded-md" />
                    </div>
                  </>
                ) : sectionIndex === 1 ? (
                  <>
                    <div className="grid grid-cols-4 gap-5">
                      {Array.from({ length: 4 }).map((__, inputIndex) => (
                        <div key={inputIndex} className="space-y-2">
                          <Skeleton className="h-4 w-16 rounded-md" />
                          <Skeleton className="h-9 w-full rounded-[6px]" />
                        </div>
                      ))}
                    </div>
                    <Skeleton className="mx-auto h-4 w-64 rounded-md" />
                  </>
                ) : (
                  <>
                    <div className="grid grid-cols-2 gap-5">
                      {Array.from({ length: 2 }).map((__, inputIndex) => (
                        <div key={inputIndex} className="space-y-2">
                          <Skeleton className="h-4 w-20 rounded-md" />
                          <Skeleton className="h-9 w-full rounded-[8px]" />
                        </div>
                      ))}
                    </div>
                    <div className="grid grid-cols-2 gap-5">
                      {Array.from({ length: 2 }).map((__, inputIndex) => (
                        <div key={inputIndex} className="space-y-2">
                          <Skeleton className="h-4 w-28 rounded-md" />
                          <Skeleton className="h-9 w-full rounded-[6px]" />
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="w-px shrink-0 self-stretch bg-[rgba(8,31,64,0.06)]" />

        <aside className="w-[400px] shrink-0 overflow-hidden px-5 py-4">
          <div className="space-y-4 rounded-xl border border-[rgba(28,51,84,0.06)] bg-white p-5">
            <Skeleton className="h-5 w-36 rounded-md" />
            <Skeleton className="h-4 w-full rounded-md" />
            <Skeleton className="h-4 w-5/6 rounded-md" />
            <Skeleton className="h-40 w-full rounded-xl" />
            <Skeleton className="h-10 w-full rounded-lg" />
          </div>
        </aside>
      </div>

      <footer className="flex shrink-0 items-center justify-end gap-4 border-t border-[rgba(8,31,64,0.06)] p-5">
        <Skeleton className="h-9 w-24 rounded-[8px]" />
        <Skeleton className="h-9 w-36 rounded-[8px]" />
      </footer>
    </main>
  );
}
