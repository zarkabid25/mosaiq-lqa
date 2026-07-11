"use client";

import React, { useState, useEffect } from "react";
import { useRouter, useParams, useSearchParams } from "next/navigation";
import { Input } from "@/components/ui/input";
import { DecimalInput } from "@/components/ui/decimal-input";
import { Button } from "@/components/ui/button";
import { ArrowLeft } from "lucide-react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Checkbox } from "@/components/ui/checkbox";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import QualityPreviewCalculator from "@/components/quality/quality-preview-calculator";
import type { Framework, RepeatedErrorSeverityPolicy } from "@/types/quality";
import { toast } from "@/lib/toast";
import {
  createClientQualityFramework,
  getQualityMeta,
  getClientQualityFrameworks,
  updateClientQualityFramework,
} from "@/services/qualityService";
import { useAppSelector } from "@/store/hooks";
import { QualityFrameworkEditorSkeleton } from "@/components/pages/sidebar-page-skeletons";

function computeNextDuplicateName(originalName: string, existingNames: string[]): string {
  const escapeRegex = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const base = originalName;
  const reNumber = new RegExp(`^${escapeRegex(base)} \\((\\d+)\\)$`);
  const used = new Set<number>();
  for (const n of existingNames) {
    if (n === base) continue;
    if (n.startsWith(`${base} (`)) {
      const m = n.match(reNumber);
      if (m?.[1]) {
        const v = parseInt(m[1], 10);
        if (!Number.isNaN(v)) used.add(v);
      }
    }
  }
  let i = 1;
  while (used.has(i)) i++;
  return `${base} (${i})`;
}

type NewFrameworkPageProps = {
  copyFromId?: string;
};

function resolveOptionKey(
  options: Array<{ key?: string; label?: string }>,
  value?: string
) {
  const normalizedValue = String(value || "").trim().toLowerCase();
  if (!normalizedValue) return "";

  const matchedOption = options.find((option) => {
    const optionKey = String(option.key || "").trim().toLowerCase();
    const optionLabel = String(option.label || "").trim().toLowerCase();
    return optionKey === normalizedValue || optionLabel === normalizedValue;
  });

  return matchedOption?.key || value || "";
}

export default function NewFrameworkPage({ copyFromId }: NewFrameworkPageProps = {}) {
  const router = useRouter();
  const params = useParams();
  const searchParams = useSearchParams();
  // Edit mode: /quality/[id]. Copy mode: copyFromId from /quality/[id]/copy
  const frameworkId = copyFromId ?? (params?.id as string | undefined);
  const isCopyMode = !!copyFromId;
  const currentUser = useAppSelector((s) => s.auth.user);
  // clientId from query (when coming from clients detail) or from current user
  const clientIdFromQuery = searchParams?.get("clientId");
  const returnTo = searchParams?.get("returnTo") ?? "/quality";
  const clientId = clientIdFromQuery || currentUser?.client_id;

  const [initial, setInitial] = useState<Framework | null>(null);
  const [frameworkLoading, setFrameworkLoading] = useState(!!frameworkId);
  const [metaLoading, setMetaLoading] = useState(true);

  const [name, setName] = useState("");
  const [summary, setSummary] = useState("");
  const [status, setStatus] = useState("Active");
  const [setDefault, setSetDefault] = useState(false);

  const [neutral, setNeutral] = useState<number | "">(0);
  const [minor, setMinor] = useState<number | "">(1);
  const [major, setMajor] = useState<number | "">(5);
  const [critical, setCritical] = useState<number | "">(25);
  const [repeatedErrorSeverityPolicy, setRepeatedErrorSeverityPolicy] =
    useState<RepeatedErrorSeverityPolicy>("neutral");

  const [modelKey, setModelKey] = useState<string>("");
  const [normalizationKey, setNormalizationKey] = useState<string>("");
  const [scoringModels, setScoringModels] = useState<any[]>([]);
  const [normalizationTypes, setNormalizationTypes] = useState<any[]>([]);
  const [maxEPT, setMaxEPT] = useState<number | "">(7);
  const [minPass, setMinPass] = useState<number | "">(95);
  const [isSaving, setIsSaving] = useState(false);

  // Load framework for edit mode
  useEffect(() => {
    if (!frameworkId || !clientId) {
      setFrameworkLoading(false);
      return;
    }
    let mounted = true;
    getClientQualityFrameworks(clientId)
      .then((list) => {
        if (!mounted) return;
        const normalized = (list || []).map((f) => {
          const thresholds = (f as any).thresholds ?? {
            minPass: (f as any).pass_threshold ?? 0,
            maxEPT: (f as any).max_ept ?? 0,
          };
          return {
            ...f,
            thresholds,
            model: (f as any).model ?? (f as any).scoring_model ?? "",
            normalization: (f as any).normalization ?? (f as any).normalization_type ?? "",
            summary: (f as any).summary ?? (f as any).description ?? "",
            status: (f as any).status ?? ((f as any).is_active ? "Active" : "Inactive"),
            isDefault: Boolean((f as any).isDefault ?? (f as any).is_default ?? false),
            severity_weights: (f as any).severity_weights ?? (f as any).weights ?? {},
            repeated_error_severity_policy:
              (f as any).repeated_error_severity_policy ?? "neutral",
          } as Framework;
        });
        const fw = normalized.find((f) => String(f.id) === frameworkId) ?? null;
        setInitial(fw);
        if (fw) {
          const baseName = fw.name || "";
          const copyName = isCopyMode
            ? computeNextDuplicateName(baseName, normalized.map((x) => x.name))
            : baseName;
          setName(copyName);
          setSummary(fw.summary || "");
          setStatus(fw.status || "Active");
          setSetDefault(isCopyMode ? false : Boolean(fw.isDefault));
          setModelKey((fw as any).scoring_model ?? (fw as any).model ?? "");
          setNormalizationKey((fw as any).normalization_type ?? (fw as any).normalization ?? "");
          setNeutral((fw.severity_weights?.neutral ?? 0) as number);
          setMinor((fw.severity_weights?.minor ?? 1) as number);
          setMajor((fw.severity_weights?.major ?? 5) as number);
          setCritical((fw.severity_weights?.critical ?? 25) as number);
          setRepeatedErrorSeverityPolicy(
            fw.repeated_error_severity_policy ?? "neutral"
          );
          setMaxEPT(fw.thresholds?.maxEPT ?? 7);
          setMinPass(fw.thresholds?.minPass ?? 95);
        }
      })
      .catch((e) => {
        console.error("Failed to load framework", e);
        toast.error(e?.message || "Failed to load framework");
      })
      .finally(() => {
        if (mounted) setFrameworkLoading(false);
      });
    return () => { mounted = false; };
  }, [frameworkId, clientId]);

  useEffect(() => {
    if (initial) {
      setModelKey((initial as any).scoring_model ?? (initial as any).model ?? "");
      setNormalizationKey((initial as any).normalization_type ?? (initial as any).normalization ?? "");
    }
  }, [initial]);

  useEffect(() => {
    let mounted = true;
    setMetaLoading(true);
    getQualityMeta()
      .then((m) => {
        if (!mounted) return;
        const nextScoringModels = m.scoring_models || [];
        const nextNormalizationTypes = m.normalization_types || [];
        setScoringModels(nextScoringModels);
        setNormalizationTypes(nextNormalizationTypes);
        if (!initial) {
          setModelKey(nextScoringModels?.[0]?.key ?? "");
          setNormalizationKey(nextNormalizationTypes?.[0]?.key ?? "");
          return;
        }

        setModelKey((current) =>
          resolveOptionKey(nextScoringModels, current || (initial as any).scoring_model || (initial as any).model)
        );
        setNormalizationKey((current) =>
          resolveOptionKey(
            nextNormalizationTypes,
            current || (initial as any).normalization_type || (initial as any).normalization
          )
        );

        if (isCopyMode && nextScoringModels.length === 1) {
          setModelKey(nextScoringModels[0]?.key ?? "");
        }
      })
      .catch((e) => console.warn("Failed to load quality meta", e))
      .finally(() => {
        if (mounted) setMetaLoading(false);
      });
    return () => { mounted = false; };
  }, [initial, isCopyMode]);

  const handleBack = () => router.push(returnTo);

  const handleSave = async () => {
    if (!name) {
      toast.error("Name is required");
      return;
    }
    if (!clientId) {
      toast.error("Unable to save. Client ID not found.");
      return;
    }
    try {
      setIsSaving(true);
      if (initial && initial.id && !isCopyMode) {
        const payload = {
          name,
          description: summary,
          severity_weights: {
            neutral: Number(neutral) || 0,
            minor: Number(minor) || 0,
            major: Number(major) || 0,
            critical: Number(critical) || 0,
          },
          repeated_error_severity_policy: repeatedErrorSeverityPolicy,
          scoring_model: modelKey,
          normalization_factor: normalizationKey === "per_1000_words" ? 1000 : undefined,
          pass_threshold: Number(minPass) || undefined,
          max_ept: Number(maxEPT) || undefined,
          is_default: Boolean(setDefault),
          is_active: status !== "Inactive",
        } as any;
        await updateClientQualityFramework(initial.id, payload);
        toast.success(`Framework "${name}" updated`);
      } else {
        const payload = {
          name,
          description: summary,
          severity_weights: {
            neutral: Number(neutral) || 0,
            minor: Number(minor) || 0,
            major: Number(major) || 0,
            critical: Number(critical) || 0,
          },
          repeated_error_severity_policy: repeatedErrorSeverityPolicy,
          scoring_model: modelKey,
          normalization_factor: normalizationKey === "per_1000_words" ? 1000 : undefined,
          pass_threshold: Number(minPass) || undefined,
          max_ept: Number(maxEPT) || undefined,
          is_default: Boolean(setDefault),
        };
        await createClientQualityFramework(clientId, payload);
        toast.success(isCopyMode ? `Framework "${name}" duplicated` : `Framework "${name}" created`);
      }
      router.push(returnTo);
    } catch (e: any) {
      console.error("Failed to save framework", e);
      toast.error(e?.message || "Failed to save framework");
    } finally {
      setIsSaving(false);
    }
  };

  // Allow client users, or admin/manager when creating for a specific client (clientId in query)
  const isClientUser = currentUser?.role === "client";
  const isAdminCreatingForClient = !isClientUser && !!clientIdFromQuery;
  if (!isClientUser && !isAdminCreatingForClient) {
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
          Unable to load. Client ID not found.
        </div>
      </main>
    );
  }

  if (frameworkLoading || metaLoading) {
    return <QualityFrameworkEditorSkeleton />;
  }

  return (
    <main className="flex-1 flex flex-col bg-white min-h-0">
      {/* Header - full width, like /clients /projects */}
      <header
        className="flex h-14 items-center px-5 py-2.5 shrink-0 border-b"
        style={{ borderColor: "rgba(8,31,64,0.06)" }}
      >
        <div className="flex gap-[13px] items-center">
          <button
            onClick={handleBack}
            aria-label="Back"
            className="flex items-center justify-center p-1 rounded-full bg-[#f5f6f8] hover:bg-[#ececee] transition-colors"
          >
            <ArrowLeft className="h-4 w-4 text-[#081f40]" />
          </button>
          <h1 className="text-[15px] font-semibold text-[#081f40] leading-normal">
            {isCopyMode
              ? "Duplicate quality framework"
              : initial
                ? "Update quality framework"
                : "New quality framework"}
          </h1>
        </div>
      </header>

      <div className="flex-1 flex overflow-hidden min-h-0">
        {/* Left column - form sections */}
        <div className="flex-1 flex flex-col gap-6 overflow-y-auto p-5">
          {/* Basics */}
          <div
            className="bg-white rounded-[10px] border overflow-hidden shrink-0 max-w-[690px]"
            style={{ borderColor: "#f0f2f4" }}
          >
            <div
              className="flex items-center px-4 py-3.5 border-b"
              style={{
                background: "rgba(8,31,64,0.02)",
                borderColor: "rgba(8,31,64,0.05)",
              }}
            >
              <h3 className="text-[13px] font-semibold text-[#081f40]">Basics</h3>
            </div>
            <div className="flex flex-col gap-5 p-5">
              <div className="flex flex-col gap-1.5 max-w-[315px]">
                <label className="text-[12px] font-medium text-[#526279] px-0.5">
                  Name*
                </label>
                <Input
                  placeholder="e.g. Telecom"
                  value={name}
                  onChange={(e: any) => setName(e.target.value)}
                  className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] placeholder:text-[#818d9d]"
                />
              </div>
              <div className="flex flex-col gap-1.5 w-full">
                <label className="text-[12px] font-medium text-[#526279] px-0.5">
                  Description
                </label>
                <textarea
                  placeholder="Enter short description"
                  value={summary}
                  onChange={(e) => setSummary(e.target.value)}
                  className="w-full h-[72px] rounded-[6px] px-2.5 py-2.5 text-[13px] border border-[#ececee] resize-none placeholder:text-[#818d9d] focus:outline-none focus:ring-0"
                />
              </div>
              <div className="flex gap-2 items-center">
                <Checkbox
                  checked={setDefault}
                  onCheckedChange={(v) => setSetDefault(Boolean(v))}
                  className="rounded-[4px] border-[rgba(8,31,64,0.2)] h-4 w-4"
                />
                <label className="text-[13px] font-medium text-[#526279]">
                  Set as default for this client
                </label>
              </div>
            </div>
          </div>

          {/* Severities & weights */}
          <div
            className="bg-white rounded-[10px] border overflow-hidden shrink-0 max-w-[690px]"
            style={{ borderColor: "#f0f2f4" }}
          >
            <div
              className="flex items-center px-4 py-3.5 border-b"
              style={{
                background: "rgba(8,31,64,0.02)",
                borderColor: "rgba(8,31,64,0.05)",
              }}
            >
              <h3 className="text-[13px] font-semibold text-[#081f40]">
                Severities & weights
              </h3>
            </div>
            <div className="flex flex-col gap-5 p-5">
              <div className="grid grid-cols-4 gap-5">
                {[
                  { label: "Neutral", value: neutral, setter: setNeutral },
                  { label: "Minor", value: minor, setter: setMinor },
                  { label: "Major", value: major, setter: setMajor },
                  { label: "Critical", value: critical, setter: setCritical },
                ].map(({ label, value, setter }) => (
                  <div key={label} className="flex flex-col gap-1.5 flex-1">
                    <label className="text-[12px] font-medium text-[#526279] px-0.5">
                      {label}
                    </label>
                    <DecimalInput
                      value={value}
                      onValueChange={setter}
                      className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] placeholder:text-[#818d9d]"
                    />
                  </div>
                ))}
              </div>
              <p className="text-[12px] font-normal text-[#526279] text-center">
                Weights are point penalties applied per error.
              </p>
            </div>
          </div>

          {/* Repeated errors */}
          <div
            className="bg-white rounded-[10px] border overflow-hidden shrink-0 max-w-[690px]"
            style={{ borderColor: "#f0f2f4" }}
          >
            <div
              className="flex items-center px-4 py-3.5 border-b"
              style={{
                background: "rgba(8,31,64,0.02)",
                borderColor: "rgba(8,31,64,0.05)",
              }}
            >
              <h3 className="text-[13px] font-semibold text-[#081f40]">
                Repeated errors
              </h3>
            </div>
            <div className="flex flex-col gap-3 p-5">
              <RadioGroup
                value={repeatedErrorSeverityPolicy}
                onValueChange={(value) =>
                  setRepeatedErrorSeverityPolicy(
                    value as RepeatedErrorSeverityPolicy
                  )
                }
                className="grid grid-cols-2 gap-3"
              >
                {[
                  {
                    value: "neutral",
                    title: "Neutral for repeated issues",
                    description: "Repeat instances use Neutral severity.",
                  },
                  {
                    value: "original",
                    title: "Keep original severity",
                    description: "Each repeat keeps its normal severity.",
                  },
                ].map((option) => (
                  <label
                    key={option.value}
                    className="flex cursor-pointer gap-3 rounded-[8px] border border-[#ececee] bg-[#fafbfb] p-3 transition-colors hover:bg-white"
                  >
                    <RadioGroupItem
                      value={option.value}
                      className="mt-0.5 border-[#1faa73] text-[#1faa73]"
                    />
                    <span className="flex min-w-0 flex-col gap-1">
                      <span className="text-[13px] font-medium text-[#081f40]">
                        {option.title}
                      </span>
                      <span className="text-[12px] leading-4 text-[#526279]">
                        {option.description}
                      </span>
                    </span>
                  </label>
                ))}
              </RadioGroup>
            </div>
          </div>

          {/* Scoring model */}
          <div
            className="bg-white rounded-[10px] border overflow-hidden shrink-0 max-w-[690px]"
            style={{ borderColor: "#f0f2f4" }}
          >
            <div
              className="flex items-center px-4 py-3.5 border-b"
              style={{
                background: "rgba(8,31,64,0.02)",
                borderColor: "rgba(8,31,64,0.05)",
              }}
            >
              <h3 className="text-[13px] font-semibold text-[#081f40]">
                Scoring model
              </h3>
            </div>
            <div className="flex flex-col gap-5 p-5">
              <div className="grid grid-cols-2 gap-5">
                <div className="flex flex-col gap-1.5">
                  <label className="text-[12px] font-medium text-[#526279] px-0.5">
                    Model
                  </label>
                  <Select value={modelKey} onValueChange={(v) => setModelKey(v)}>
                    <SelectTrigger
                      className="h-9 w-full rounded-[8px] px-2.5 bg-[#fafbfb] border-[#ececee] text-[13px]"
                      style={{ borderColor: "#ececee" }}
                    >
                      <SelectValue placeholder="Select" />
                    </SelectTrigger>
                    <SelectContent>
                      {scoringModels.length > 0 ? (
                        scoringModels.map((s) => (
                          <SelectItem key={s.key} value={s.key}>
                            {s.label}
                          </SelectItem>
                        ))
                      ) : (
                        <>
                          <SelectItem value="model_a">
                            Model A — EPT Pass/Fail + Lin
                          </SelectItem>
                          <SelectItem value="model_b">
                            Model B — Score Only
                          </SelectItem>
                        </>
                      )}
                    </SelectContent>
                  </Select>
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-[12px] font-medium text-[#526279] px-0.5">
                    Normalization
                  </label>
                  <Select
                    value={normalizationKey}
                    onValueChange={(v) => setNormalizationKey(v)}
                  >
                    <SelectTrigger
                      className="h-9 w-full rounded-[8px] px-2.5 bg-[#fafbfb] border-[#ececee] text-[13px]"
                      style={{ borderColor: "#ececee" }}
                    >
                      <SelectValue placeholder="Select" />
                    </SelectTrigger>
                    <SelectContent>
                      {normalizationTypes.length > 0 ? (
                        normalizationTypes.map((n) => (
                          <SelectItem key={n.key} value={n.key}>
                            {n.label}
                          </SelectItem>
                        ))
                      ) : (
                        <>
                          <SelectItem value="per_1000_words">
                            per 1,000 words
                          </SelectItem>
                          <SelectItem value="per_100_segments">
                            per 100 segments
                          </SelectItem>
                        </>
                      )}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-5">
                <div className="flex flex-col gap-1.5">
                  <label className="text-[12px] font-medium text-[#526279] px-0.5">
                    Max EPT (T)
                  </label>
                  <DecimalInput
                    placeholder="e.g. 7.5"
                    value={maxEPT}
                    onValueChange={setMaxEPT}
                    className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] placeholder:text-[#818d9d]"
                  />
                </div>
                <div className="flex flex-col gap-1.5">
                  <label className="text-[12px] font-medium text-[#526279] px-0.5">
                    Minimum pass score % (p)
                  </label>
                  <DecimalInput
                    placeholder="e.g. 95"
                    value={minPass}
                    onValueChange={setMinPass}
                    className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] placeholder:text-[#818d9d]"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Vertical divider */}
        <div
          className="w-px shrink-0 self-stretch"
          style={{ background: "rgba(8,31,64,0.06)" }}
        />

        {/* Right column - Preview calculator */}
        <aside className="w-[400px] shrink-0 overflow-y-auto px-5 py-4">
          <QualityPreviewCalculator
            weights={{
              neutral: Number(neutral) || 0,
              minor: Number(minor) || 0,
              major: Number(major) || 0,
              critical: Number(critical) || 0,
            }}
            thresholds={{
              maxEPT: Number(maxEPT) || 0,
              minPass: Number(minPass) || 0,
            }}
            initial={{
              minor: 4,
              major: 2,
              critical: 1,
              words: 2500,
              segments: 200,
            }}
          />
        </aside>
      </div>

      {/* Footer */}
      <footer
        className="flex items-center justify-end gap-4 p-5 shrink-0 border-t"
        style={{ borderColor: "rgba(8,31,64,0.06)" }}
      >
        <Button
          variant="outline"
          onClick={handleBack}
          className="h-9 rounded-[8px] px-4 bg-[#f7f8f9] border-[1.3px] text-[13px] font-medium text-[rgba(8,31,64,0.8)] hover:bg-[#ececee]"
          style={{ borderColor: "rgba(8,31,64,0.03)" }}
        >
          Cancel
        </Button>
        <Button
          onClick={handleSave}
          disabled={isSaving}
          className="h-9 rounded-[8px] px-3.5 bg-[#1faa73] hover:bg-[#1a9666] text-white text-[14px] font-medium"
        >
          {isSaving
            ? initial && !isCopyMode
              ? "Updating..."
              : isCopyMode
                ? "Duplicating..."
                : "Creating..."
            : initial && !isCopyMode
              ? "Update framework"
              : isCopyMode
                ? "Duplicate framework"
                : "Create framework"}
        </Button>
      </footer>
    </main>
  );
}
