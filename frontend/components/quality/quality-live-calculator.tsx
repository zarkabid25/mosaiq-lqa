"use client";

import React, { useMemo, useState } from "react";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectTrigger,
  SelectContent,
  SelectItem,
  SelectValue,
} from "@/components/ui/select";
import type { Framework } from "@/types/quality";

export default function QualityLiveCalculator({
  frameworks,
  initialFrameworkId,
  weights,
}: {
  frameworks: Framework[];
  initialFrameworkId?: number | null;
  // optional severity weights to use for WEP calculation
  weights?: {
    neutral?: number;
    minor?: number;
    major?: number;
    critical?: number;
  };
}) {
  const [selectedFrameworkId, setSelectedFrameworkId] = useState<number | null>(
    initialFrameworkId ?? frameworks[0]?.id ?? null
  );
  const [minorCount, setMinorCount] = useState<number>(4);
  const [majorCount, setMajorCount] = useState<number>(2);
  const [criticalCount, setCriticalCount] = useState<number>(1);
  const [wordsCount, setWordsCount] = useState<number>(2500);
  const [segmentsCount, setSegmentsCount] = useState<number>(100);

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
    <aside className="md:col-span-3 space-y-4 md:max-w-[320px]">
      <Card className="rounded-xl p-4 border border-gray-200">
        <h3 className="text-base font-semibold text-gray-900 mb-2">
          Live Calculator (demo)
        </h3>
        <p className="text-xs text-gray-600 mb-3">
          Pick a framework and adjust counts to see WEP, EPT, and Score% (for
          Model A).
        </p>

        <div className="space-y-3">
          <div>
            <label className="text-xs text-gray-700">Framework</label>
            <Select
              value={String(selectedFrameworkId ?? frameworks[0]?.id ?? "")}
              onValueChange={(v) => setSelectedFrameworkId(Number(v))}
            >
              <SelectTrigger className="mt-1 text-sm w-full h-11 rounded-xl">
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

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className="text-xs text-gray-600">Minor</label>
              <Input
                value={minorCount}
                onChange={(e: any) =>
                  setMinorCount(Number(e.target.value || 0))
                }
                className="mt-1 text-sm rounded-xl h-12 px-3 border border-gray-200 placeholder:text-gray-400"
              />
            </div>
            <div>
              <label className="text-xs text-gray-600">Major</label>
              <Input
                value={majorCount}
                onChange={(e: any) =>
                  setMajorCount(Number(e.target.value || 0))
                }
                className="mt-1 text-sm rounded-xl h-12 px-3 border border-gray-200 placeholder:text-gray-400"
              />
            </div>
            <div>
              <label className="text-xs text-gray-600">Critical</label>
              <Input
                value={criticalCount}
                onChange={(e: any) =>
                  setCriticalCount(Number(e.target.value || 0))
                }
                className="mt-1 text-sm rounded-xl h-12 px-3 border border-gray-200 placeholder:text-gray-400"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs text-gray-600">
                Words (if word-based)
              </label>
              <Input
                value={wordsCount}
                onChange={(e: any) =>
                  setWordsCount(Number(e.target.value || 0))
                }
                className="mt-1 text-sm rounded-xl h-12 px-3 border border-gray-200 placeholder:text-gray-400"
              />
            </div>
            <div>
              <label className="text-xs text-gray-600">
                Segments (if segment-based)
              </label>
              <Input
                value={segmentsCount}
                onChange={(e: any) =>
                  setSegmentsCount(Number(e.target.value || 0))
                }
                className="mt-1 text-sm rounded-xl h-12 px-3 border border-gray-200 placeholder:text-gray-400"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 mt-2">
            <div className="rounded-xl border border-gray-200 p-4">
              <div className="text-xs text-gray-500">WEP</div>
              <div className="text-xl md:text-2xl font-semibold text-gray-900">
                {wep.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-gray-200 p-4">
              <div className="text-xs text-gray-500">Normalization (N)</div>
              <div className="text-xl md:text-2xl font-semibold text-gray-900">
                {normalizationN.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-gray-200 p-4">
              <div className="text-xs text-gray-500">EPT</div>
              <div className="text-xl md:text-2xl font-semibold text-gray-900">
                {ept.toFixed(2)}
              </div>
            </div>
            <div className="rounded-xl border border-gray-200 p-4">
              <div className="text-xs text-gray-500">Score %</div>
              <div className="text-xl md:text-2xl font-semibold text-gray-900">
                {scorePercent.toFixed(2)}
              </div>
            </div>
          </div>

          <div>
            <span className="inline-flex items-center px-3 py-1 rounded-full bg-gray-100 text-gray-700 text-xs">
              {passFail}
            </span>
          </div>
        </div>
      </Card>

      <Card className="rounded-[14px] p-4">
        <h4 className="text-xs font-semibold mb-2">Formula (Model A)</h4>
        <div className="text-xs text-gray-600">
          Score% = 100 − ((100 − P) / T) × EPT — where T = Max EPT, P = Min Pass
          Score%.
        </div>
      </Card>
    </aside>
  );
}
