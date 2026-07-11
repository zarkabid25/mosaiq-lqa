"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { getClientQualityFrameworks } from "@/services/qualityService";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";

interface QualityFrameworkStepProps {
  data: any;
  onChange: (d: any) => void;
  project?: any;
  projectId?: number;
  useExternalFrameworks?: boolean;
  frameworks?: any[];
}

export default function QualityFrameworkStep({
  data,
  onChange,
  project,
  projectId,
  useExternalFrameworks = false,
  frameworks: providedFrameworks,
}: QualityFrameworkStepProps) {
  const [frameworks, setFrameworks] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const loadFrameworks = async () => {
    if (useExternalFrameworks && !providedFrameworks) {
      setLoading(true);
      return;
    }

    if (providedFrameworks) {
      setFrameworks(providedFrameworks);
      setLoading(false);
      return;
    }

    console.debug(
      "Loading quality frameworks for project:",
      project,
      projectId
    );
    console.debug(project?.client);
    // project.client may be either an id or an object { id }
    let clientId: any = project?.client ?? projectId;
    if (!clientId) return;
    if (typeof clientId === "object" && clientId?.id) {
      clientId = clientId.id;
    }
    setLoading(true);
    try {
      const list = await getClientQualityFrameworks(clientId);
      setFrameworks(list || []);

      // Auto-select default framework if available and not already selected
      if (list && list.length > 0) {
        const defaultFramework = list.find(
          (f: any) =>
            f.is_default ||
            f.default ||
            f.isDefault ||
            f.default_framework ||
            f.is_default_framework
        );
        if (
          defaultFramework &&
          (data?.selectedFrameworkId === undefined ||
            data?.selectedFrameworkId === null)
        ) {
          onChange({ ...data, selectedFrameworkId: defaultFramework.id });
        }
      }
    } catch (e) {
      setFrameworks([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (useExternalFrameworks && !providedFrameworks) {
      setLoading(true);
      return;
    }

    if (providedFrameworks) {
      setLoading(false);
      setFrameworks(providedFrameworks);
      if (providedFrameworks.length > 0) {
        const defaultFramework = providedFrameworks.find(
          (f: any) =>
            f.is_default ||
            f.default ||
            f.isDefault ||
            f.default_framework ||
            f.is_default_framework
        );
        if (
          defaultFramework &&
          (data?.selectedFrameworkId === undefined ||
            data?.selectedFrameworkId === null)
        ) {
          onChange({ ...data, selectedFrameworkId: defaultFramework.id });
        }
      }
      return;
    }

    loadFrameworks();
  }, [project, projectId, providedFrameworks, useExternalFrameworks]);

  return (
    <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
      <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
        <div className="flex items-center justify-between">
          <div>
            <CardTitle className="text-[13px] font-semibold leading-normal text-[#081f40]">
              Quality framework <span className="text-[#d64545]">*</span>
            </CardTitle>
            <p className="mt-1 text-[12px] text-[#526279]">
              Select a quality framework to continue. You can create or edit quality frameworks in the Quality Frameworks section for more control.
            </p>
          </div>
          <Button
            variant="ghost"
            size="icon"
            onClick={loadFrameworks}
            disabled={loading}
            title="Refresh frameworks"
            className="h-8 w-8 rounded-full text-[#526279] hover:bg-transparent hover:text-[#081f40]"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </Button>
        </div>
      </CardHeader>
      <CardContent className="p-[16px]">
        <div className="w-full max-w-[320px]">
          <Select
            value={String(data.selectedFrameworkId ?? "")}
            onValueChange={(val) => {
              const n = Number(val);
              onChange({
                ...data,
                selectedFrameworkId: !isNaN(n) ? n : undefined,
              });
            }}
          >
            <SelectTrigger className="h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] tracking-[0.14px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
              <SelectValue
                placeholder={loading ? "Loading..." : "Select a framework"}
              />
            </SelectTrigger>
            <SelectContent>
              {frameworks.length === 0 ? (
                <SelectItem value="none" disabled>
                  {loading ? "Loading..." : "No frameworks"}
                </SelectItem>
              ) : (
                frameworks.map((f: any) => (
                  <SelectItem key={f.id} value={String(f.id)}>
                    {f.name}
                  </SelectItem>
                ))
              )}
            </SelectContent>
          </Select>
        </div>
      </CardContent>
    </Card>
  );
}
