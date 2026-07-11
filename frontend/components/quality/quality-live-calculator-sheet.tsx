"use client";

import React, { useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
  SelectValue,
} from "@/components/ui/select";
import { X, Check } from "lucide-react";
import type { Framework } from "@/types/quality";

export default function QualityLiveCalculatorSheet({
  frameworks,
  initialFrameworkId,
  weights,
  onClose,
}: {
  frameworks: Framework[];
  initialFrameworkId?: number | null;
  weights?: {
    neutral?: number;
    minor?: number;
    major?: number;
    critical?: number;
  };
  onClose: () => void;
}) {
  const [selectedFrameworkId, setSelectedFrameworkId] = useState<number | null>(
    initialFrameworkId ?? frameworks[0]?.id ?? null
  );
  const [minorCount, setMinorCount] = useState<number>(4);
  const [majorCount, setMajorCount] = useState<number>(2);
  const [criticalCount, setCriticalCount] = useState<number>(1);
  const [wordsCount, setWordsCount] = useState<number>(2500);
  const [segmentsCount, setSegmentsCount] = useState<number>(200);

  const selectedFramework = useMemo(() => {
    return (
      frameworks.find((f) => f.id === selectedFrameworkId) || frameworks[0]
    );
  }, [frameworks, selectedFrameworkId]);

  const normalizationN = useMemo(() => {
    return wordsCount > 0 ? Number((wordsCount / 1000).toFixed(2)) : 0;
  }, [wordsCount]);

  const wep = useMemo(() => {
    const wMinor = weights?.minor ?? 5;
    const wMajor = weights?.major ?? 8;
    const wCritical = weights?.critical ?? 6;
    return (
      minorCount * wMinor + majorCount * wMajor + criticalCount * wCritical
    );
  }, [minorCount, majorCount, criticalCount, weights]);

  const ept = useMemo(() => {
    return normalizationN > 0 ? Number((wep / normalizationN).toFixed(2)) : 0;
  }, [wep, normalizationN]);

  const scorePercent = useMemo(() => {
    const P = Number(String(selectedFramework?.thresholds?.minPass || 0));
    const T = Number(selectedFramework?.thresholds?.maxEPT || 1);
    if (!T || T === 0) return 0;
    const val = 100 - ((100 - P) / T) * ept;
    return Number(val.toFixed(2));
  }, [selectedFramework, ept]);

  const passFail = useMemo(() => {
    const P = Number(String(selectedFramework?.thresholds?.minPass || 0));
    return scorePercent >= P ? "PASS" : "FAIL";
  }, [selectedFramework, scorePercent]);

  return (
    <div
      className="flex flex-col"
      style={{
        position: "fixed",
        width: 460,
        height: "100vh",
        top: 0,
        right: 0,
        background: "#FFFFFF",
        borderRadius: "4px 0px 0px 4px",
        zIndex: 50,
        flex: "none",
        boxShadow: "-4px 0 24px rgba(0,0,0,0.08)",
      }}
    >
      {/* Header */}
      <div
        className="flex flex-col shrink-0"
        style={{
          padding: "16px 20px",
          background: "#FFFFFF",
        }}
      >
        <div className="flex items-center justify-between w-full">
          <h2
            style={{
              fontFamily: "Inter, sans-serif",
              fontWeight: 600,
              fontSize: 16,
              lineHeight: "normal",
              letterSpacing: 0,
              color: "#081F40",
            }}
          >
            Live calculator
          </h2>
          <button
            type="button"
            onClick={onClose}
            className="flex items-center justify-center w-6 h-6 rounded hover:bg-black/5 transition-colors shrink-0"
            aria-label="Close"
          >
            <X
              size={16}
              style={{
                color: "rgba(8, 31, 64, 0.8)",
                strokeWidth: 1.3,
              }}
            />
          </button>
        </div>
      </div>

      {/* Divider */}
      <div
        style={{
          width: "100%",
          height: 1,
          background: "#ECECEE",
          flex: "none",
        }}
      />

      {/* Scrollable content */}
      <div
        className="flex flex-col overflow-y-auto"
        style={{
          padding: "16px 20px",
          gap: 24,
          width: 460,
          flex: 1,
          minHeight: 0,
        }}
      >
        <p
          className="w-full"
          style={{
            fontFamily: "Roboto, sans-serif",
            fontWeight: 400,
            fontSize: 13,
            lineHeight: "21px",
            letterSpacing: "0.14px",
            color: "rgba(8, 31, 64, 0.7)",
          }}
        >
          Pick a framework and adjust counts to see scores.
        </p>

        <div className="flex flex-col gap-6 w-full max-w-[420px]">
          {/* Framework select */}
          <div className="flex flex-col gap-[6px] min-h-[57px]">
            <label
              style={{
                fontFamily: "Inter, sans-serif",
                fontWeight: 500,
                fontSize: 12,
                lineHeight: "15px",
                letterSpacing: "0.14px",
                color: "#526279",
              }}
            >
              Framework
            </label>
            <Select
              value={String(selectedFrameworkId ?? frameworks[0]?.id ?? "")}
              onValueChange={(v) => setSelectedFrameworkId(Number(v))}
            >
              <SelectTrigger
                className="h-[36px] w-full [&>svg]:h-[14px] [&>svg]:w-[14px]"
                style={{
                  background: "#FAFBFB",
                  border: "1px solid #ECECEE",
                  borderRadius: 8,
                  padding: "8px 10px",
                }}
              >
                <SelectValue placeholder="Framework" />
              </SelectTrigger>
              <SelectContent>
                {frameworks.map((f) => (
                  <SelectItem key={f.id} value={String(f.id)}>
                    {f.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {/* Minor, Major, Critical */}
          <div className="flex flex-row gap-4 w-full">
            {[
              { label: "Minor", value: minorCount, setter: setMinorCount },
              { label: "Major", value: majorCount, setter: setMajorCount },
              { label: "Critical", value: criticalCount, setter: setCriticalCount },
            ].map(({ label, value, setter }) => (
              <div key={label} className="flex flex-col gap-[6px] flex-1 min-w-0">
                <label
                  style={{
                    fontFamily: "Inter, sans-serif",
                    fontWeight: 500,
                    fontSize: 12,
                    lineHeight: "15px",
                    letterSpacing: "0.14px",
                    color: "#526279",
                  }}
                >
                  {label}
                </label>
                <Input
                  type="number"
                  value={value}
                  onChange={(e) => setter(Number(e.target.value) || 0)}
                  className="h-[36px] px-[10px] [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                  style={{
                    background: "#FFFFFF",
                    border: "1px solid #ECECEE",
                    borderRadius: 6,
                    fontFamily: "Inter, sans-serif",
                    fontSize: 13,
                    letterSpacing: "0.14px",
                    color: "#081F40",
                  }}
                />
              </div>
            ))}
          </div>

          {/* Words, Segments */}
          <div className="flex flex-row gap-4 w-full items-end">
            <div className="flex flex-col gap-[6px] flex-1 min-w-0">
              <label
                style={{
                  fontFamily: "Inter, sans-serif",
                  fontWeight: 500,
                  fontSize: 12,
                  lineHeight: "15px",
                  letterSpacing: "0.14px",
                  color: "#526279",
                }}
              >
                Words (if word-based)
              </label>
              <Input
                type="number"
                value={wordsCount}
                onChange={(e) => setWordsCount(Number(e.target.value) || 0)}
                className="h-[36px] px-[10px] [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                style={{
                  background: "#FFFFFF",
                  border: "1px solid #ECECEE",
                  borderRadius: 6,
                  fontFamily: "Inter, sans-serif",
                  fontSize: 13,
                  letterSpacing: "0.14px",
                  color: "#081F40",
                }}
              />
            </div>
            <div className="flex flex-col gap-[6px] flex-1 min-w-0">
              <label
                className="whitespace-nowrap"
                style={{
                  fontFamily: "Inter, sans-serif",
                  fontWeight: 500,
                  fontSize: 12,
                  lineHeight: "15px",
                  letterSpacing: "0.14px",
                  color: "#526279",
                }}
              >
                Segments (if segment-based)
              </label>
              <Input
                type="number"
                value={segmentsCount}
                onChange={(e) => setSegmentsCount(Number(e.target.value) || 0)}
                className="h-[36px] px-[10px] [appearance:textfield] [&::-webkit-outer-spin-button]:appearance-none [&::-webkit-inner-spin-button]:appearance-none"
                style={{
                  background: "#FFFFFF",
                  border: "1px solid #ECECEE",
                  borderRadius: 6,
                  fontFamily: "Inter, sans-serif",
                  fontSize: 13,
                  letterSpacing: "0.14px",
                  color: "#081F40",
                }}
              />
            </div>
          </div>

          {/* Status tag */}
          <div
            className="inline-flex items-center justify-center gap-1 rounded-full w-fit"
            style={{
              height: 22,
              padding: "2px 8px",
              ...(passFail === "FAIL"
                ? {
                    background: "rgba(207, 73, 44, 0.1)",
                    border: "1px solid rgba(207, 73, 44, 0.04)",
                  }
                : {
                    background: "rgba(31, 170, 115, 0.1)",
                    border: "1px solid rgba(31, 170, 115, 0.04)",
                  }),
            }}
          >
            {passFail === "FAIL" ? (
              <X
                size={12}
                style={{ color: "#CF492C", flexShrink: 0 }}
                strokeWidth={2.5}
              />
            ) : (
              <Check
                size={12}
                style={{ color: "#1FAA73", flexShrink: 0 }}
                strokeWidth={2.5}
              />
            )}
            <span
              style={{
                fontFamily: "Inter, sans-serif",
                fontWeight: 500,
                fontSize: 12,
                lineHeight: "16px",
                color: passFail === "FAIL" ? "#CF492C" : "#1FAA73",
              }}
            >
              {passFail}
            </span>
          </div>

          {/* Score cards 2x2 */}
          <div className="flex flex-col gap-3 w-full">
            <div className="flex flex-row gap-3 w-full">
              <ScoreCard label="WEP" value={wep.toFixed(2)} />
              <ScoreCard
                label="Normalization (N)"
                value={normalizationN.toFixed(2)}
              />
            </div>
            <div className="flex flex-row gap-3 w-full">
              <ScoreCard label="EPT" value={ept.toFixed(2)} />
              <ScoreCard label="Score %" value={scorePercent.toFixed(2)} />
            </div>
          </div>

          {/* Formula card */}
          <div
            className="flex flex-col gap-3 p-[18px]"
            style={{
              background: "rgba(8, 31, 64, 0.02)",
              border: "1px solid rgba(8, 31, 64, 0.04)",
              borderRadius: 12,
            }}
          >
            <h4
              style={{
                fontFamily: "Inter, sans-serif",
                fontWeight: 600,
                fontSize: 12,
                lineHeight: "15px",
                textTransform: "uppercase",
                color: "#081F40",
              }}
            >
              FORMULA (MODEL A)
            </h4>
            <p
              style={{
                fontFamily: "Roboto, sans-serif",
                fontWeight: 400,
                fontSize: 12,
                lineHeight: "18px",
                color: "rgba(8, 31, 64, 0.7)",
              }}
            >
              Score% = 100 − ((100 − P) / T) × EPT — where T = Max EPT, P = Min
              Pass Score%.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

function ScoreCard({ label, value }: { label: string; value: string }) {
  const isUppercase = ["WEP", "EPT"].includes(label);
  return (
    <div
      className="flex flex-col gap-4 p-[18px] flex-1 min-w-0"
      style={{
        background: "rgba(8, 31, 64, 0.02)",
        border: "1px solid rgba(8, 31, 64, 0.04)",
        borderRadius: 12,
      }}
    >
      <div
        style={{
          fontFamily: "Inter, sans-serif",
          fontWeight: 500,
          fontSize: 11,
          lineHeight: "13px",
          textTransform: isUppercase ? "uppercase" : "none",
          color: "rgba(8, 31, 64, 0.8)",
        }}
      >
        {label}
      </div>
      <div
        style={{
          fontFamily: "Inter, sans-serif",
          fontWeight: 600,
          fontSize: 15,
          lineHeight: "18px",
          color: "#081F40",
        }}
      >
        {value}
      </div>
    </div>
  );
}
