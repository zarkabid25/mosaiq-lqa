"use client";

import { useRouter } from "next/navigation";
import { ArrowLeft, ChevronRight } from "lucide-react";
import ResourcesTab from "@/components/clients/resources-tab";
import { useAppSelector } from "@/store/hooks";

export default function ResourcesPage() {
  const router = useRouter();
  const currentUser = useAppSelector((s) => s.auth.user);
  const clientId = currentUser?.client_id;

  if (currentUser?.role !== "client") {
    return (
      <main className="flex-1 bg-white p-8">
        <div className="text-center text-gray-600">
          This page is available to client users only.
        </div>
      </main>
    );
  }

  if (!clientId) {
    return (
      <main className="flex-1 bg-white p-8">
        <div className="text-center text-gray-600">
          Unable to load resources. Client ID not found.
        </div>
      </main>
    );
  }

  return (
    <main className="flex-1 overflow-auto bg-white">
      <div className="border-b border-[rgba(8,31,64,0.06)] px-5 py-[10px]">
        <div className="flex items-start gap-[13px]">
          <button
            type="button"
            onClick={() => router.back()}
            className="mt-0.5 flex h-6 w-6 items-center justify-center rounded-full bg-[#F5F6F8] text-[#081F40]"
            aria-label="Go back"
          >
            <ArrowLeft className="h-4 w-4" strokeWidth={1.8} />
          </button>
          <div>
            <p className="text-[15px] font-semibold text-[#081F40]">Clients</p>
            <div className="mt-1 flex items-center gap-1 text-[12px] text-[rgba(8,31,64,0.7)]">
              <span>Clients</span>
              <ChevronRight className="h-[13px] w-[13px]" strokeWidth={1.7} />
              <span>Resources</span>
            </div>
          </div>
        </div>
      </div>

      <div className="pb-6 pt-2">
        <section className="px-5 pt-2">
          <ResourcesTab clientId={String(clientId)} />
        </section>
      </div>
    </main>
  );
}
