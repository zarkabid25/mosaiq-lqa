"use client"

import { useEffect, useState } from "react"
import { AlertCircle } from "lucide-react"

import { ChooseModelsStep } from "@/components/job-creation/choose-models-step"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import type { JobAgentConfigPayload } from "@/services/jobService"

const DEFAULT_AI_CONFIG: JobAgentConfigPayload = {
  agent1: {
    provider: "",
    model: "",
    temperature: 1,
    batchSize: 50,
  },
  agent2: {
    provider: "",
    model: "",
    temperature: 1,
    batchSize: 50,
  },
}

interface FailedQueueJobConfig {
  id: number
  jobName: string
  failureReason?: string | null
  failureModel?: string | null
}

type FailedAgent = "ai1" | "ai2"

function getPayloadAgentKey(failedAgent: FailedAgent): "agent1" | "agent2" {
  return failedAgent === "ai1" ? "agent1" : "agent2"
}

function getFailedModelName(
  failureReason?: string | null,
  failureModel?: string | null,
) {
  if (failureModel) {
    return failureModel
  }

  const match = String(failureReason || "").match(/model\s+'([^']+)'/i)
  return match?.[1] || ""
}

interface AiFailedConfigModalProps {
  isOpen: boolean
  job: FailedQueueJobConfig | null
  failedAgent: FailedAgent
  isSubmitting: boolean
  onClose: () => void
  onSubmit: (jobId: number, payload: JobAgentConfigPayload) => Promise<void>
}

export function AiFailedConfigModal({
  isOpen,
  job,
  failedAgent,
  isSubmitting,
  onClose,
  onSubmit,
}: AiFailedConfigModalProps) {
  const [config, setConfig] = useState<JobAgentConfigPayload>(DEFAULT_AI_CONFIG)
  const failedAgentKey = getPayloadAgentKey(failedAgent)
  const failedModelName = getFailedModelName(job?.failureReason, job?.failureModel)

  useEffect(() => {
    if (!isOpen) {
      return
    }

    setConfig(DEFAULT_AI_CONFIG)
  }, [isOpen, job?.id])

  const selectedAgentConfig = config[failedAgentKey]
  const isValid = Boolean(selectedAgentConfig.provider) && Boolean(selectedAgentConfig.model)

  const handleSubmit = async () => {
    if (!job || !isValid || isSubmitting) {
      return
    }

    await onSubmit(job.id, config)
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && !isSubmitting && onClose()}>
      <DialogContent className="max-w-4xl max-h-[88vh] overflow-hidden flex flex-col">
        <DialogHeader>
          <DialogTitle className="text-xl font-semibold text-[#081f40]">
            Retry AI Configuration
          </DialogTitle>
          <DialogDescription className="text-sm text-[#526279]">
            Update the failed agent configuration for {job?.jobName || "this job"} and switch it
            to a new model.
          </DialogDescription>
        </DialogHeader>

        {job?.failureReason ? (
          <div className="mt-2 flex items-start gap-3 rounded-[10px] border border-[rgba(207,73,44,0.16)] bg-[rgba(207,73,44,0.06)] px-4 py-3">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#cf492c]" />
            <div className="min-w-0">
              <p className="text-[12px] font-semibold uppercase tracking-[0.04em] text-[#cf492c]">
                Failure reason
              </p>
              <p className="mt-1 text-sm text-[#7a2f1d]">{job.failureReason}</p>
            </div>
          </div>
        ) : null}

        <div className="mt-4 flex-1 overflow-y-auto pr-1">
          <div className="mb-4 rounded-[10px] border border-[rgba(8,31,64,0.06)] bg-[rgba(8,31,64,0.03)] px-4 py-3 text-sm text-[#526279]">
            {failedAgent === "ai1"
              ? "Agent 1 failed. The switch-model request will use the Agent 1 provider and model you select below."
              : "Agent 2 failed. The switch-model request will use the Agent 2 provider and model you select below."}
          </div>
          <ChooseModelsStep
            data={config}
            onChange={setConfig}
            jobId={job?.id ?? 0}
            visibleAgents={[failedAgentKey]}
            disabledModelsByAgent={{
              [failedAgentKey]: failedModelName ? [failedModelName] : [],
            }}
          />
        </div>

        <div className="mt-4 flex justify-end gap-3 border-t border-[#ececee] pt-4">
          <Button
            type="button"
            variant="outline"
            onClick={onClose}
            disabled={isSubmitting}
            className="px-6"
          >
            Cancel
          </Button>
          <Button
            type="button"
            onClick={handleSubmit}
            disabled={!isValid || isSubmitting}
            className="px-6 bg-[#00ab7d] text-white hover:bg-[#009970]"
          >
            {isSubmitting ? "Saving..." : "Switch Model & Resume"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  )
}
