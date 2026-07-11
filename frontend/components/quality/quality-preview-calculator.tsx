"use client";

import React, { useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import { X, Check } from "lucide-react";

export default function QualityPreviewCalculator({
  weights,
  thresholds,
  initial = { minor: 4, major: 2, critical: 1, words: 2500, segments: 200 },
}: {
  weights?: {
    neutral?: number;
    minor?: number;
    major?: number;
    critical?: number;
  };
  thresholds?: { maxEPT?: number; minPass?: number };
  initial?: {
    minor?: number;
    major?: number;
    critical?: number;
    words?: number;
    segments?: number;
  };
}) {
  const [minorCount, setMinorCount] = useState<number>(initial.minor ?? 4);
  const [majorCount, setMajorCount] = useState<number>(initial.major ?? 2);
  const [criticalCount, setCriticalCount] = useState<number>(
    initial.critical ?? 1
  );
  const [wordsCount, setWordsCount] = useState<number>(initial.words ?? 2500);
  const [segmentsCount, setSegmentsCount] = useState<number>(
    initial.segments ?? 200
  );

  const wMinor = weights?.minor ?? 5;
  const wMajor = weights?.major ?? 8;
  const wCritical = weights?.critical ?? 6;

  const normalizationN = useMemo(() => {
    return wordsCount > 0 ? Number((wordsCount / 1000).toFixed(2)) : 0;
  }, [wordsCount]);

  const wep = useMemo(() => {
    return (
      minorCount * wMinor + majorCount * wMajor + criticalCount * wCritical
    );
  }, [minorCount, majorCount, criticalCount, wMinor, wMajor, wCritical]);

  const ept = useMemo(() => {
    return normalizationN > 0 ? Number((wep / normalizationN).toFixed(2)) : 0;
  }, [wep, normalizationN]);

  const scorePercent = useMemo(() => {
    const P = Number(String(thresholds?.minPass || 0));
    const T = Number(thresholds?.maxEPT || 1);
    if (!T || T === 0) return 0;
    const val = 100 - ((100 - P) / T) * ept;
    return Number(val.toFixed(2));
  }, [thresholds, ept]);

  const passFail = useMemo(() => {
    const P = Number(String(thresholds?.minPass || 0));
    return scorePercent >= P ? "PASS" : "FAIL";
  }, [thresholds, scorePercent]);

  return (
    <aside className="flex flex-col gap-6 w-full">
      <div className="flex flex-col gap-3">
        <h3 className="text-[16px] font-semibold text-[#081f40] leading-normal">
          Preview calculator
        </h3>
        <p
          className="text-[13px] font-normal leading-[21px]"
          style={{ color: "rgba(8,31,64,0.7)" }}
        >
          Adjust counts to preview the framework's scoring behavior.
        </p>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <div className="flex flex-col gap-1.5 flex-1">
          <label className="text-[12px] font-medium text-[#526279] px-0.5">
            Minor
          </label>
          <Input
            value={minorCount}
            onChange={(e: any) =>
              setMinorCount(Number(e.target.value || 0))
            }
            className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] text-[#081f40]"
          />
        </div>
        <div className="flex flex-col gap-1.5 flex-1">
          <label className="text-[12px] font-medium text-[#526279] px-0.5">
            Major
          </label>
          <Input
            value={majorCount}
            onChange={(e: any) =>
              setMajorCount(Number(e.target.value || 0))
            }
            className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] text-[#081f40]"
          />
        </div>
        <div className="flex flex-col gap-1.5 flex-1">
          <label className="text-[12px] font-medium text-[#526279] px-0.5">
            Critical
          </label>
          <Input
            value={criticalCount}
            onChange={(e: any) =>
              setCriticalCount(Number(e.target.value || 0))
            }
            className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] text-[#081f40]"
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4">
        <div className="flex flex-col gap-1.5 flex-1">
          <label className="text-[12px] font-medium text-[#526279] px-0.5">
            Words
          </label>
          <Input
            value={wordsCount}
            onChange={(e: any) =>
              setWordsCount(Number(e.target.value || 0))
            }
            className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] text-[#081f40]"
          />
        </div>
        <div className="flex flex-col gap-1.5 flex-1">
          <label className="text-[12px] font-medium text-[#526279] px-0.5">
            Segments
          </label>
          <Input
            value={segmentsCount}
            onChange={(e: any) =>
              setSegmentsCount(Number(e.target.value || 0))
            }
            className="h-9 rounded-[6px] px-2.5 text-[13px] border-[#ececee] text-[#081f40]"
          />
        </div>
      </div>

      {/* FAIL/PASS badge - Figma: FAIL red pill, PASS green */}
      <div
        className={`inline-flex items-center justify-center gap-1 px-2 py-0.5 rounded-full w-fit ${
          passFail === "FAIL"
            ? "bg-[rgba(207,73,44,0.1)] border border-[rgba(207,73,44,0.04)]"
            : "bg-[rgba(31,170,115,0.1)] border border-[rgba(31,170,115,0.2)]"
        }`}
      >
        {passFail === "FAIL" ? (
          <X className="h-3 w-3 text-[#cf492c] shrink-0" />
        ) : (
          <Check className="h-3 w-3 text-[#1faa73] shrink-0" />
        )}
        <span
          className={`text-[12px] font-medium ${
            passFail === "FAIL" ? "text-[#cf492c]" : "text-[#1faa73]"
          }`}
        >
          {passFail}
        </span>
      </div>

      {/* Result boxes - Figma: 2x2 grid, bg rgba(8,31,64,0.02), rounded-12px, p-18px */}
      <div className="grid grid-cols-2 gap-3">
        <div
          className="flex flex-col gap-4 p-[18px] rounded-[12px]"
          style={{
            background: "rgba(8,31,64,0.02)",
            border: "1px solid rgba(8,31,64,0.02)",
          }}
        >
          <p className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.8)]">
            WEP
          </p>
          <p className="text-[15px] font-semibold text-[#081f40]">
            {wep.toFixed(2)}
          </p>
        </div>
        <div
          className="flex flex-col gap-4 p-[18px] rounded-[12px]"
          style={{
            background: "rgba(8,31,64,0.02)",
            border: "1px solid rgba(8,31,64,0.02)",
          }}
        >
          <p className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.8)]">
            Normalization (N)
          </p>
          <p className="text-[15px] font-semibold text-[#081f40]">
            {normalizationN.toFixed(2)}
          </p>
        </div>
        <div
          className="flex flex-col gap-4 p-[18px] rounded-[12px]"
          style={{
            background: "rgba(8,31,64,0.02)",
            border: "1px solid rgba(8,31,64,0.02)",
          }}
        >
          <p className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.8)]">
            EPT
          </p>
          <p className="text-[15px] font-semibold text-[#081f40]">
            {ept.toFixed(2)}
          </p>
        </div>
        <div
          className="flex flex-col gap-4 p-[18px] rounded-[12px]"
          style={{
            background: "rgba(8,31,64,0.02)",
            border: "1px solid rgba(8,31,64,0.02)",
          }}
        >
          <p className="text-[11px] font-medium uppercase text-[rgba(8,31,64,0.8)]">
            Score %
          </p>
          <p className="text-[15px] font-semibold text-[#081f40]">
            {scorePercent.toFixed(2)}
          </p>
        </div>
      </div>
    </aside>
  );
}
