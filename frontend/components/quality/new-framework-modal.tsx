"use client";

import React, { useState, useEffect } from "react";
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
import type { Props } from "@/types/new-framework-modal";
import type { Framework, RepeatedErrorSeverityPolicy } from "@/types/quality";
import { toast } from "@/lib/toast";
import {
  createClientQualityFramework,
  getQualityMeta,
} from "@/services/qualityService";
import { updateClientQualityFramework } from "@/services/qualityService";

export default function NewFrameworkModal({
  isOpen,
  onClose,
  frameworks,
  onSave,
  initial,
  clientId,
}: Props) {
  const [name, setName] = useState("");
  const [summary, setSummary] = useState("");
  const [status, setStatus] = useState("Active");
  const [setDefault, setSetDefault] = useState(false);

  // severity weights
  const [neutral, setNeutral] = useState<number | "">(0);
  const [minor, setMinor] = useState<number | "">(1);
  const [major, setMajor] = useState<number | "">(5);
  const [critical, setCritical] = useState<number | "">(25);
  const [repeatedErrorSeverityPolicy, setRepeatedErrorSeverityPolicy] =
    useState<RepeatedErrorSeverityPolicy>("neutral");

  // model/normalization/thresholds (store keys from backend meta)
  const [modelKey, setModelKey] = useState<string>("");
  const [normalizationKey, setNormalizationKey] = useState<string>("");
  const [scoringModels, setScoringModels] = useState<any[]>([]);
  const [normalizationTypes, setNormalizationTypes] = useState<any[]>([]);
  const [maxEPT, setMaxEPT] = useState<number | "">(7);
  const [minPass, setMinPass] = useState<number | "">(95);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (initial) {
      setName(initial.name || "");
      setSummary(initial.summary || "");
      setStatus(initial.status || "Active");
      setSetDefault(Boolean(initial.isDefault));
      setModelKey(
        (initial as any).scoring_model ?? (initial as any).model ?? ""
      );
      setNormalizationKey(
        (initial as any).normalization_type ??
        (initial as any).normalization ??
        ""
      );
      setMaxEPT(initial.thresholds?.maxEPT ?? "");
      setMinPass(initial.thresholds?.minPass ?? "");
      setRepeatedErrorSeverityPolicy(
        initial.repeated_error_severity_policy ?? "neutral"
      );
    } else {
      // reset to defaults when no initial
      setName("");
      setSummary("");
      setStatus("Active");
      setSetDefault(false);
      setModelKey("");
      setNormalizationKey("");
      setMaxEPT(7);
      setMinPass(95);
      setRepeatedErrorSeverityPolicy("neutral");
    }
  }, [initial]);

  useEffect(() => {
    if (!isOpen) {
      setName("");
      setSummary("");
      setStatus("Active");
      setSetDefault(false);
      setNeutral(0);
      setMinor(1);
      setMajor(5);
      setCritical(25);
      setRepeatedErrorSeverityPolicy("neutral");
      setModelKey(scoringModels[0]?.key ?? "");
      setNormalizationKey(normalizationTypes[0]?.key ?? "");
      setMaxEPT(7);
      setMinPass(95);
    }
  }, [isOpen, scoringModels, normalizationTypes]);

  useEffect(() => {
    let mounted = true;
    getQualityMeta()
      .then((m) => {
        if (!mounted) return;
        setScoringModels(m.scoring_models || []);
        setNormalizationTypes(m.normalization_types || []);
        if (!initial) {
          setModelKey(m.scoring_models?.[0]?.key ?? "");
          setNormalizationKey(m.normalization_types?.[0]?.key ?? "");
        }
      })
      .catch((e) => {
        console.warn("Failed to load quality meta", e);
      });
    return () => {
      mounted = false;
    };
  }, [initial]);

  if (!isOpen) return null;

  const handleSave = async () => {
    if (!name) {
      toast.error("Name is required");
      return;
    }
    try {
      setIsSaving(true);
      // If editing, call update API and persist changes
      if (initial) {
        if (!initial.id) {
          throw new Error("Initial framework is missing id");
        }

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

        const updated = await updateClientQualityFramework(
          (initial as any).id,
          payload
        );

        // map server response into UI-friendly Framework (parent handles toast)
        onSave?.(updated);
        onClose();
        return;
      }

      // Creating new framework: require clientId
      if (!clientId) {
        const tid = toast.error(
          () => (
            <div className="relative">
              <div>Missing client id for creating framework</div>
              <button
                aria-label="Dismiss"
                onClick={() => toast.dismiss(tid)}
                className="absolute top-2 right-2 inline-flex items-center justify-center w-8 h-8 rounded-md bg-black text-white text-sm"
              >
                ✕
              </button>
            </div>
          ),
          { duration: 0 }
        );
        return;
      }

      const payload = {
        name,
        severity_weights: {
          neutral: Number(neutral) || 0,
          minor: Number(minor) || 0,
          major: Number(major) || 0,
          critical: Number(critical) || 0,
        },
        repeated_error_severity_policy: repeatedErrorSeverityPolicy,
        scoring_model: modelKey,
        // derive normalization_factor from selected normalization key
        normalization_factor:
          normalizationKey === "per_1000_words" ? 1000 : undefined,
        pass_threshold: Number(minPass) || undefined,
        max_ept: Number(maxEPT) || undefined,
        is_default: Boolean(setDefault),
      };

      const created = await createClientQualityFramework(clientId, payload);

      // Normalize/enrich server response into the UI `Framework` shape so
      // existing components can rely on `thresholds`, `model`, `normalization`,
      // and `summary` fields.
      const modelLabel =
        scoringModels.find((s) => s.key === (created as any).scoring_model)
          ?.label ?? (created as any).scoring_model;
      const normLabel =
        normalizationTypes.find(
          (n) => n.key === (created as any).normalization_type
        )?.label ?? (created as any).normalization_type;

      const enriched: Framework = {
        ...(created as any),
        // UI expects `summary` instead of `description`
        summary: (created as any).description ?? (created as any).summary ?? "",
        // human-friendly labels for display
        model: modelLabel,
        normalization: normLabel,
        // map thresholds for UI (minPass / maxEPT)
        thresholds: {
          minPass:
            (created as any).pass_threshold ??
            (created as any).thresholds?.minPass ??
            0,
          maxEPT:
            (created as any).max_ept ??
            (created as any).thresholds?.maxEPT ??
            0,
        },
        // map status
        status: (created as any).is_active === false ? "Inactive" : "Active",
        // ensure severity_weights exist under same name
        severity_weights: (created as any).severity_weights ??
          (created as any).weights ?? {
          neutral: 0,
          minor: 0,
          major: 0,
          critical: 0,
        },
        repeated_error_severity_policy:
          (created as any).repeated_error_severity_policy ?? "neutral",
        isDefault: Boolean((created as any).is_default),
      } as Framework;

      // parent handles toast
      onSave?.(enriched);
      onClose();
    } catch (e: any) {
      console.error("Failed to save framework", e);
      toast.error(e?.message || "Failed to save framework");
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 bg-black/30 flex items-center justify-center z-50 p-4"
      role="dialog"
      aria-modal="true"
    >
      <div
        className="bg-white rounded-[14px] shadow-xl w-full max-w-[1120px] h-[85vh] flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header - Figma: 56px, border-b rgba(8,31,64,0.06) */}
        <header
          className="flex h-14 items-center px-5 py-2.5 shrink-0 border-b"
          style={{ borderColor: "rgba(8,31,64,0.06)" }}
        >
          <div className="flex gap-[13px] items-center">
            <button
              onClick={onClose}
              aria-label="Close"
              className="flex items-center justify-center p-1 rounded-full bg-[#f5f6f8] hover:bg-[#ececee] transition-colors"
            >
              <ArrowLeft className="h-4 w-4 text-[#081f40]" />
            </button>
            <h2
              className="text-[15px] font-semibold text-[#081f40] leading-normal"
              style={{ letterSpacing: "var(--tracking-normal, 0px)" }}
            >
              {initial ? "Edit quality framework" : "New quality framework"}
            </h2>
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
                <h3 className="text-[13px] font-semibold text-[#081f40]">
                  Basics
                </h3>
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
                    <Select
                      value={modelKey}
                      onValueChange={(v) => setModelKey(v)}
                    >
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

        {/* Footer - Figma: Cancel #f7f8f9, Save #1faa73 */}
        <footer
          className="flex items-center justify-end gap-4 p-5 shrink-0 border-t"
          style={{ borderColor: "rgba(8,31,64,0.06)" }}
        >
          <Button
            variant="outline"
            onClick={onClose}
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
            {isSaving ? "Saving..." : "Save framework"}
          </Button>
        </footer>
      </div>
    </div>
  );
}
