"use client";

import { useState, useEffect } from "react";
import { useAppSelector } from "@/store/hooks";
import { useRouter } from "next/navigation";
import { Calculator, Plus, Search } from "lucide-react";
import { toast } from "@/lib/toast";
import QualityFrameworksTable from "@/components/quality/quality-frameworks-table";
import QualityLiveCalculatorSheet from "@/components/quality/quality-live-calculator-sheet";
import { ConfirmationModal } from "@/components/clients/confirmation-modal";
import {
  getClientQualityFrameworks,
  setClientQualityFrameworkDefault,
  deleteClientQualityFramework,
} from "@/services/qualityService";
import type { Framework } from "@/types/quality";
import { QualityContentSkeleton } from "@/components/pages/sidebar-page-skeletons";
import QualityEmptyState from "@/components/quality/quality-empty-state";

export default function QualityPage() {
  const router = useRouter();
  const currentUser = useAppSelector((s) => s.auth.user);
  const clientId = currentUser?.client_id;

  const [frameworks, setFrameworks] = useState<Framework[]>([]);
  const [frameworksLoading, setFrameworksLoading] = useState(false);
  const [selectedFrameworkId, setSelectedFrameworkId] = useState<number | null>(
    null
  );
  const [qualitySearch, setQualitySearch] = useState("");
  const [showLiveCalculator, setShowLiveCalculator] = useState(false);

  // Delete confirmation
  const [confirmDeleteFrameworkOpen, setConfirmDeleteFrameworkOpen] =
    useState(false);
  const [pendingDeleteFrameworkId, setPendingDeleteFrameworkId] = useState<
    number | null
  >(null);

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
          Unable to load quality frameworks. Client ID not found.
        </div>
      </main>
    );
  }

  useEffect(() => {
    const load = async () => {
      try {
        setFrameworksLoading(true);
        const list = await getClientQualityFrameworks(clientId);

        const normalized = (list || []).map((f) => {
          const thresholds = (f as any).thresholds ?? {
            minPass: (f as any).pass_threshold ?? 0,
            maxEPT: (f as any).max_ept ?? 0,
          };

          const model = (f as any).model ?? (f as any).scoring_model ?? "";
          const normalization =
            (f as any).normalization ?? (f as any).normalization_type ?? "";
          const summary =
            (f as any).summary ?? (f as any).description ?? undefined;
          const status =
            (f as any).status ?? ((f as any).is_active ? "Active" : "Disabled");
          const isDefault = Boolean(
            (f as any).isDefault ?? (f as any).is_default ?? false
          );

          return {
            ...f,
            thresholds,
            model,
            normalization,
            summary,
            status,
            isDefault,
            severity_weights:
              (f as any).severity_weights ?? (f as any).weights ?? {},
            repeated_error_severity_policy:
              (f as any).repeated_error_severity_policy ?? "neutral",
          } as Framework;
        });

        setFrameworks(normalized);

        const defaultFw = normalized.find((f) => f.isDefault);
        if (defaultFw) {
          setSelectedFrameworkId(defaultFw.id);
        } else if (normalized.length > 0) {
          setSelectedFrameworkId(normalized[0].id);
        }
      } catch (e: any) {
        console.error("Failed to load quality frameworks", e);
        toast.error(e?.message || "Failed to load quality frameworks");
      } finally {
        setFrameworksLoading(false);
      }
    };

    load();
  }, [clientId]);

  return (
    <main className="flex-1 overflow-auto bg-white p-6">
      {frameworksLoading ? (
        <QualityContentSkeleton />
      ) : frameworks.length === 0 ? (
        <QualityEmptyState onCreateFramework={() => router.push("/quality/new")} />
      ) : (
        <div
          className="flex flex-col gap-4"
          style={{ fontFamily: "Inter, sans-serif" }}
        >
          <div
            className="flex flex-row items-center justify-between gap-2"
            style={{ padding: "14px 0", fontFamily: "Inter, sans-serif" }}
          >
            <div
              className="flex items-stretch shrink-0 overflow-hidden"
              style={{
                width: 360,
                height: 36,
                border: "1px solid #E5E7EB",
                borderRadius: 8,
                background: "white",
              }}
            >
              <div
                className="flex min-w-0 flex-1 items-center gap-2"
                style={{
                  paddingLeft: 12,
                  paddingRight: 12,
                  background: "white",
                }}
              >
                <Search
                  style={{ width: 18, height: 18, flexShrink: 0, color: "#6B7280" }}
                />
                <input
                  type="text"
                  value={qualitySearch}
                  onChange={(e) => setQualitySearch(e.target.value)}
                  placeholder="Search by Name"
                  className="flex-1 min-w-0 border-none bg-transparent outline-none placeholder:text-[#6B7280]"
                  style={{
                    fontFamily: "Inter, sans-serif",
                    fontSize: 13,
                    fontWeight: 400,
                    color: "rgba(8,31,64,0.85)",
                    lineHeight: 1.21,
                  }}
                />
              </div>
            </div>

            <div className="flex flex-row items-center gap-[15px]">
              <button
                type="button"
                onClick={() => setShowLiveCalculator((v) => !v)}
                className="flex h-9 shrink-0 items-center justify-center gap-2 rounded-[8px] border px-3"
                style={{
                  background: "#FAFBFB",
                  borderWidth: "1.3px",
                  borderColor: "#F0F1F3",
                }}
              >
                <Calculator style={{ width: 14, height: 14, flexShrink: 0, color: "#384A65" }} />
                <span
                  className="text-[13px] font-medium leading-[1.21]"
                  style={{ color: "#384A65" }}
                >
                  Live calculator
                </span>
              </button>

              <button
                type="button"
                onClick={() => router.push("/quality/new")}
                className="flex shrink-0 items-center justify-center gap-2 rounded-[8px] transition-colors hover:opacity-90"
                style={{
                  padding: "10px 12px 10px 10px",
                  background: "#1FAA73",
                  color: "#FFFFFF",
                  fontSize: 13,
                  fontWeight: 500,
                  lineHeight: 1.21,
                  fontFamily: "Inter, sans-serif",
                  border: "none",
                  cursor: "pointer",
                }}
              >
                <Plus style={{ width: 14, height: 14, flexShrink: 0 }} />
                New framework
              </button>
            </div>
          </div>

          <div className="relative min-h-0 flex-1">
            <div className="w-full min-w-0">
              <QualityFrameworksTable
                className="w-full"
                frameworks={frameworks.filter((f) => {
                  const q = qualitySearch.trim().toLowerCase();
                  if (!q) return true;
                  return f.name.toLowerCase().includes(q);
                })}
                onSetDefault={async (id: number) => {
                  try {
                    const updated = await setClientQualityFrameworkDefault(
                      clientId,
                      id
                    );

                    setFrameworks((prev) =>
                      prev.map((p) =>
                        p.id === (updated as any).id
                          ? (updated as any)
                          : { ...p, isDefault: p.id === (updated as any).id }
                      )
                    );

                    setSelectedFrameworkId((updated as any).id);
                    toast.success("Default framework updated");
                  } catch (e: any) {
                    console.error("Failed to set default framework", e);
                    toast.error(
                      e?.message || "Failed to set default framework"
                    );
                  }
                }}
                onDuplicate={(id: number) => {
                  router.push(`/quality/${id}/copy`);
                }}
                onDisable={(id: number) => {
                  setFrameworks((prev) => {
                    const updated = prev.map((p) =>
                      p.id === id
                        ? { ...p, status: "Disabled", isDefault: false }
                        : p
                    );
                    if (selectedFrameworkId === id) {
                      const firstActive = updated.find(
                        (f) => f.status !== "Disabled"
                      );
                      setSelectedFrameworkId(firstActive?.id ?? null);
                    }
                    return updated;
                  });
                  toast.success("Framework disabled");
                }}
                onDelete={(id: number) => {
                  setPendingDeleteFrameworkId(id);
                  setConfirmDeleteFrameworkOpen(true);
                }}
                onEdit={(id: number) => {
                  router.push(`/quality/${id}`);
                }}
              />
            </div>

            {showLiveCalculator && (
              <QualityLiveCalculatorSheet
                frameworks={frameworks}
                initialFrameworkId={selectedFrameworkId}
                onClose={() => setShowLiveCalculator(false)}
              />
            )}
          </div>
        </div>
      )}

      <ConfirmationModal
        isOpen={confirmDeleteFrameworkOpen}
        onClose={() => {
          setConfirmDeleteFrameworkOpen(false);
          setPendingDeleteFrameworkId(null);
        }}
        onConfirm={async () => {
          if (pendingDeleteFrameworkId === null) return;
          try {
            const res = await deleteClientQualityFramework(
              pendingDeleteFrameworkId
            );
            if (!res.success) throw new Error("Delete failed");

            setFrameworks((prev) => {
              const updated = prev.filter(
                (f) => f.id !== pendingDeleteFrameworkId
              );
              if (
                selectedFrameworkId === pendingDeleteFrameworkId &&
                updated.length > 0
              ) {
                setSelectedFrameworkId(updated[0].id);
              }
              return updated;
            });

            toast.success("Framework deleted");
          } catch (e: any) {
            console.error("Failed to delete framework", e);
            toast.error(e?.message || "Failed to delete framework");
          } finally {
            setConfirmDeleteFrameworkOpen(false);
            setPendingDeleteFrameworkId(null);
          }
        }}
        title="Delete Framework"
        message={`Are you sure you want to delete "${frameworks.find((f) => f.id === pendingDeleteFrameworkId)?.name || ""
          }"? This action cannot be undone.`}
        confirmText="Delete"
        variant="danger"
      />
    </main>
  );
}
