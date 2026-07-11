"use client"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Input } from "@/components/ui/input"
import { useEffect, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import {
  getAiProviders,
  getAiProviderDefaultModels,
  createAiJob,
  type AiProviderDefaultModelsResponse,
  type AiProvidersResponse,
  type JobAgentConfigPayload,
} from "@/services/jobService"
import {
  estimateCostByFileUploadId,
  estimateCostByFiles,
  estimateCostByWordCount,
  getJobCostEstimate,
  type CostByModel,
  type CostEstimateSegmentSelection,
  type JobCostEstimateResponse,
} from "@/services/costEstimationService"

interface ChooseModelsStepProps {
  data: JobAgentConfigPayload
  onChange: (data: any) => void
  jobId: number
  visibleAgents?: Array<"agent1" | "agent2">
  disabledModelsByAgent?: Partial<Record<"agent1" | "agent2", string[]>>
  useExternalAiData?: boolean
  aiProvidersResponse?: AiProvidersResponse
  aiDefaultModelsResponse?: AiProviderDefaultModelsResponse | {
    success?: boolean
    data?: Record<string, string[]>
  }
  // Pre-job cost-estimate inputs. When `jobId` is unknown (e.g. the
  // one-pager flow defers draft creation until submit), `POST /lqa/cost-estimate/`
  // is hit ONCE and the per-model cost table is cached locally so subsequent
  // agent picks are instant client-side lookups, not new network round trips.
  //
  // Three sources, in fastest-first order:
  //   1. `fileUploadId` — preferred. File is already on the server (from the
  //      bulk-upload step). Backend skips re-upload + (for whole-file estimates)
  //      skips the parse entirely by reading cached counts. ~10–50× faster.
  //   2. `costEstimateFile` — raw File object, server re-uploads + re-parses.
  //   3. `wordCount` — no file at all, raw number.
  fileUploadId?: number
  costEstimateFile?: File
  wordCount?: number
  sourceLanguage?: string
  targetLanguage?: string
  sourceColumn?: string
  targetColumn?: string
  // Mirrors the Job model's segment-selection fields. When provided,
  // the pre-job cost-estimate call prices only the segments AI will
  // actually run on (Row Range / Percentage / Number of Words),
  // matching the runtime AI filter. Backend priority when multiple
  // are non-zero: row range > percentage > number_of_words.
  segmentSelection?: CostEstimateSegmentSelection
  // When false, hides per-agent cost rows and the total-cost block.
  // The cost-estimate fetches still run so toggling back on is instant.
  showPricing?: boolean
}

interface PrejobCostTable {
  costByModel: CostByModel[]
  totalSegments: number
  totalSourceWords: number
  totalTargetWords: number
  totalWords: number
  pricingLastUpdated: string | null
}

export function ChooseModelsStep({
  data,
  onChange,
  jobId,
  visibleAgents = ["agent1", "agent2"],
  disabledModelsByAgent = {},
  useExternalAiData = false,
  aiProvidersResponse,
  aiDefaultModelsResponse,
  fileUploadId,
  costEstimateFile,
  wordCount,
  sourceLanguage,
  targetLanguage,
  sourceColumn,
  targetColumn,
  segmentSelection,
  showPricing = true,
}: ChooseModelsStepProps) {
  const [providers, setProviders] = useState<any[]>([])
  const [models, setModels] = useState<{ [providerId: string]: any[] }>({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [loadingModels, setLoadingModels] = useState<{ [providerId: string]: boolean }>({})
  const [costEstimate, setCostEstimate] = useState<JobCostEstimateResponse["data"] | null>(null)

  // Debounce segmentSelection so typing in Row Range / Percentage /
  // Number of Words doesn't fire a cost-estimate request on every
  // keystroke. Toggles still settle within 1s.
  const [debouncedSegmentSelection, setDebouncedSegmentSelection] = useState<
    CostEstimateSegmentSelection | undefined
  >(segmentSelection)
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedSegmentSelection(segmentSelection), 1000)
    return () => clearTimeout(timer)
  }, [segmentSelection])
  // While the debounce timer is still pending, segmentSelection !==
  // debouncedSegmentSelection — show skeletons immediately rather than
  // letting the stale price linger for up to 1s before the refetch starts.
  const isSegmentDebouncePending =
    JSON.stringify(segmentSelection ?? null) !==
    JSON.stringify(debouncedSegmentSelection ?? null)

  // Cache the per-model cost table in React Query, keyed on the file (or
  // raw word count) identity. The cache is global, so:
  //   - Strict Mode's double-invocation no longer fires two requests
  //   - Switching between tabs in the multi-file flow re-uses the
  //     already-fetched table for each file instead of re-issuing the
  //     POST /lqa/cost-estimate/ call
  //   - Clicking different agents/providers stays a pure client-side
  //     lookup against the cached table.
  //
  // The query is gated on the user actually having picked both agents:
  // there's nothing to display until then, and we don't want to burn a
  // network call per uploaded file just because the panel mounted.
  // Cache key uses the most stable identity available:
  //   - file_upload_id (server-assigned, stable across re-renders)
  //   - else file metadata (name/size/lastModified)
  //   - else raw word count
  const prejobFetchKey = fileUploadId
    ? `id:${fileUploadId}`
    : costEstimateFile
      ? `file:${costEstimateFile.name}:${costEstimateFile.size}:${costEstimateFile.lastModified}`
      : wordCount && wordCount > 0
        ? `words:${wordCount}`
        : null

  const hasBothAgentsPicked = Boolean(
    data.agent1?.provider &&
      data.agent1?.model &&
      data.agent2?.provider &&
      data.agent2?.model,
  )

  // Segment selection is part of the cache key: toggling Row Range ↔
  // Percentage ↔ Number of Words refetches a fresh estimate. When the
  // filter is in an invalid state the parent passes `undefined` and we
  // skip the fetch entirely (no point pricing a half-typed input).
  const segmentKey = debouncedSegmentSelection
    ? debouncedSegmentSelection.allSegment
      ? "all"
      : `f:${debouncedSegmentSelection.initialRowNumber ?? 0}-${debouncedSegmentSelection.finalRowNumber ?? 0}-${debouncedSegmentSelection.percentage ?? 0}-${debouncedSegmentSelection.numberOfWords ?? 0}`
    : "none"

  const { data: prejobCostTable = null, isFetching: isPrejobFetching } = useQuery<PrejobCostTable | null>({
    queryKey: [
      "prejobCostEstimate",
      prejobFetchKey,
      sourceLanguage ?? "",
      targetLanguage ?? "",
      sourceColumn ?? "",
      targetColumn ?? "",
      segmentKey,
    ],
    enabled:
      !jobId && Boolean(prejobFetchKey) && hasBothAgentsPicked,
    queryFn: async () => {
      const res = fileUploadId
        ? await estimateCostByFileUploadId(
            fileUploadId,
            sourceLanguage,
            targetLanguage,
            debouncedSegmentSelection,
            sourceColumn,
            targetColumn,
          )
        : costEstimateFile
          ? await estimateCostByFiles(
              [costEstimateFile],
              sourceColumn,
              targetColumn,
              sourceLanguage,
              targetLanguage,
              debouncedSegmentSelection,
            )
          : await estimateCostByWordCount(
              wordCount as number,
              sourceLanguage,
              targetLanguage,
              debouncedSegmentSelection,
            )
      if (!res?.success || !res.data) return null
      const summary = res.data.summary
      return {
        costByModel: res.data.cost_by_model || [],
        totalSegments: summary?.total_segments ?? 0,
        totalSourceWords: summary?.total_source_words ?? 0,
        totalTargetWords: summary?.total_target_words ?? 0,
        totalWords: summary?.total_words ?? wordCount ?? 0,
        pricingLastUpdated: res.data.pricing_last_updated ?? null,
      }
    },
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
  })

  // Per-job cost estimate (when a job draft already exists). Resolving
  // agent provider IDs → original names requires `providers` to be
  // loaded, so the query is gated on that too.
  const agent1ProviderOriginal =
    providers.find((p) => p.id === data.agent1?.provider)?.originalName ?? data.agent1?.provider ?? ""
  const agent2ProviderOriginal =
    providers.find((p) => p.id === data.agent2?.provider)?.originalName ?? data.agent2?.provider ?? ""
  const agent1ModelName = String(data.agent1?.model ?? "")
  const agent2ModelName = String(data.agent2?.model ?? "")

  const { data: perJobCostEstimate = null, isFetching: isPerJobFetching } = useQuery<
    JobCostEstimateResponse["data"] | null
  >({
    queryKey: [
      "perJobCostEstimate",
      jobId,
      agent1ProviderOriginal,
      agent1ModelName,
      agent2ProviderOriginal,
      agent2ModelName,
    ],
    enabled:
      Boolean(jobId) && hasBothAgentsPicked && providers.length > 0,
    queryFn: async () => {
      const params = {
        agent1_provider: agent1ProviderOriginal,
        agent1_model: agent1ModelName,
        agent2_provider: agent2ProviderOriginal,
        agent2_model: agent2ModelName,
      }
      console.log("[cost-estimate] per-job fetch", { jobId, params })
      const res = await getJobCostEstimate(jobId, params)
      return res.success ? res.data : null
    },
    staleTime: 5 * 60 * 1000,
    gcTime: 10 * 60 * 1000,
  })

  const mapProvider = (p: any) => ({
    id: String(p.id),
    name: p.provider_display || p.provider,
    originalName: p.provider,
    models: Array.isArray(p.models)
      ? p.models.map((modelName: string, index: number) => ({
          id: String(index),
          name: modelName,
        }))
      : [],
  })

  const applyProvidersResponse = (res: AiProvidersResponse) => {
    if (!res || !res.success || !Array.isArray(res.data)) {
      console.error('Unexpected response structure:', res)
      setError('Failed to load providers: Unexpected response structure')
      return
    }

    const mappedProviders = res.data.map(mapProvider)
    setProviders(mappedProviders)
    setModels((prev) => {
      const next = { ...prev }
      mappedProviders.forEach((provider) => {
        if (!next[provider.id] || next[provider.id].length === 0) {
          next[provider.id] = provider.models
        }
      })
      return next
    })
  }

  const getDefaultModelsByProviderName = (): Record<string, string[]> => {
    const response = aiDefaultModelsResponse as any
    const data = response?.data && typeof response.data === "object"
      ? response.data
      : undefined

    if (data) return data as Record<string, string[]>

    if (Array.isArray(response?.models) && response?.provider) {
      return { [response.provider]: response.models }
    }

    return {}
  }

  useEffect(() => {
    if (!aiProvidersResponse) {
      if (useExternalAiData) setLoading(true)
      return
    }
    setLoading(true)
    setError(null)
    applyProvidersResponse(aiProvidersResponse)
    setLoading(false)
  }, [aiProvidersResponse, useExternalAiData])

  useEffect(() => {
    if (!providers.length || !aiDefaultModelsResponse) return

    const defaultModelsByName = getDefaultModelsByProviderName()
    if (Object.keys(defaultModelsByName).length === 0) return

    setModels((prev) => {
      const next = { ...prev }
      providers.forEach((provider) => {
        const providerModels =
          defaultModelsByName[provider.originalName] ||
          defaultModelsByName[provider.name] ||
          defaultModelsByName[String(provider.originalName).toLowerCase()] ||
          defaultModelsByName[String(provider.name).toLowerCase()]

        if (Array.isArray(providerModels)) {
          next[provider.id] = providerModels.map((modelName: string, index: number) => ({
            id: String(index),
            name: modelName,
          }))
        }
      })
      return next
    })
  }, [aiDefaultModelsResponse, providers])

  async function fetchProviders() {
    if (useExternalAiData && !aiProvidersResponse) {
      setLoading(true)
      return
    }

    if (aiProvidersResponse) {
      setLoading(true)
      setError(null)
      applyProvidersResponse(aiProvidersResponse)
      setLoading(false)
      return
    }

    try {
      setLoading(true)
      setError(null)
      console.log('Fetching AI providers...')

      const res = await getAiProviders()
      console.log('AI providers response:', res)

      applyProvidersResponse(res)
    } catch (err) {
      console.error("Failed to fetch AI providers:", err)
      setError(`Failed to load AI providers: ${err instanceof Error ? err.message : 'Unknown error'}`)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (useExternalAiData || aiProvidersResponse) return
    fetchProviders()
  }, [aiProvidersResponse, useExternalAiData])

  const getProviderOriginalName = (providerId: string) =>
    providers.find((p) => p.id === providerId)?.originalName ?? providerId

  // Drive the displayed costEstimate. Per-job mode hits the per-job
  // endpoint reactively; pre-job mode looks both agents up in the cached
  // cost-by-model table.
  useEffect(() => {
    const { agent1, agent2 } = data
    const hasBothAgents = Boolean(
      agent1?.provider &&
        agent1?.model &&
        agent2?.provider &&
        agent2?.model &&
        providers.length > 0,
    )
    if (!hasBothAgents) {
      setCostEstimate(null)
      return
    }

    const agent1Provider = getProviderOriginalName(agent1.provider)
    const agent2Provider = getProviderOriginalName(agent2.provider)
    const agent1Model = String(agent1.model)
    const agent2Model = String(agent2.model)

    let cancelled = false

    if (jobId) {
      // Per-job mode: cost estimate is driven by the useQuery above and
      // mirrored into `costEstimate` by a separate effect.
      return
    }

    if (!prejobCostTable) {
      // Cached table not ready yet (or not available); the cache effect
      // above will populate it and re-run this effect.
      return
    }

    const matches = (entry: CostByModel, provider: string, model: string) => {
      const entryProvider = String(entry?.provider ?? "").toLowerCase()
      const entryModel = String(entry?.model ?? "")
      return (
        entryProvider === provider.toLowerCase() && entryModel === model
      )
    }
    const agent1Entry = prejobCostTable.costByModel.find((entry) =>
      matches(entry, agent1Provider, agent1Model),
    )
    const agent2Entry = prejobCostTable.costByModel.find((entry) =>
      matches(entry, agent2Provider, agent2Model),
    )
    const agent1Cost = agent1Entry?.estimated_total_cost ?? 0
    const agent2Cost = agent2Entry?.estimated_total_cost ?? 0
    if (!agent1Entry || !agent2Entry) {
      console.warn("[cost-estimate] missing pricing entry for selection", {
        agent1: { agent1Provider, agent1Model, found: Boolean(agent1Entry) },
        agent2: { agent2Provider, agent2Model, found: Boolean(agent2Entry) },
      })
    }
    setCostEstimate({
      job_id: 0,
      file_name: costEstimateFile?.name ?? "",
      total_segments: prejobCostTable.totalSegments,
      total_source_words: prejobCostTable.totalSourceWords,
      total_target_words: prejobCostTable.totalTargetWords,
      total_words: prejobCostTable.totalWords,
      agent1: {
        provider: agent1Provider,
        model: agent1Model,
        estimated_input_tokens: agent1Entry?.estimated_input_cost ?? 0,
        estimated_output_tokens: agent1Entry?.estimated_output_cost ?? 0,
        supports_caching: agent1Entry?.supports_caching ?? false,
        estimated_input_cost: agent1Entry?.estimated_input_cost ?? 0,
        estimated_output_cost: agent1Entry?.estimated_output_cost ?? 0,
        estimated_cache_savings: agent1Entry?.estimated_cache_savings ?? 0,
        estimated_cost: agent1Cost,
      },
      agent2: {
        provider: agent2Provider,
        model: agent2Model,
        estimated_input_tokens: agent2Entry?.estimated_input_cost ?? 0,
        estimated_output_tokens: agent2Entry?.estimated_output_cost ?? 0,
        supports_caching: agent2Entry?.supports_caching ?? false,
        estimated_input_cost: agent2Entry?.estimated_input_cost ?? 0,
        estimated_output_cost: agent2Entry?.estimated_output_cost ?? 0,
        estimated_cache_savings: agent2Entry?.estimated_cache_savings ?? 0,
        estimated_cost: agent2Cost,
      },
      combined_total_cost: agent1Cost + agent2Cost,
      pricing_last_updated: prejobCostTable.pricingLastUpdated,
    })

    return () => {
      cancelled = true
    }
  }, [
    jobId,
    prejobCostTable,
    costEstimateFile,
    data.agent1?.provider,
    data.agent1?.model,
    data.agent2?.provider,
    data.agent2?.model,
    providers,
  ])

  // Mirror the per-job useQuery result into the displayed costEstimate.
  useEffect(() => {
    if (!jobId) return
    if (!hasBothAgentsPicked) {
      setCostEstimate(null)
      return
    }
    setCostEstimate(perJobCostEstimate ?? null)
  }, [jobId, hasBothAgentsPicked, perJobCostEstimate])

  const fetchModelsForProvider = async (providerId: string, providerName: string) => {
    if (aiDefaultModelsResponse) return

    try {
      setLoadingModels(prev => ({ ...prev, [providerId]: true }))

      // Find the provider to get the original name for API call
      const provider = providers.find(p => p.id === providerId)
      const originalProviderName = provider?.originalName || providerName

      console.log('Fetching models for provider:', originalProviderName)
      const response = await getAiProviderDefaultModels(originalProviderName)
      console.log('Models API response:', response)

      if (response.success && Array.isArray(response.models)) {
        // Map string array to expected format with id and name
        const mappedModels = response.models.map((modelName: string, index: number) => ({
          id: String(index),
          name: modelName,
        }))

        setModels(prev => ({ ...prev, [providerId]: mappedModels }))
        console.log('Models loaded for provider', providerName, ':', mappedModels)
      } else {
        console.error('Failed to load models for provider:', providerName, response)
        setModels(prev => ({ ...prev, [providerId]: [] }))
      }
    } catch (err) {
      console.error('Error fetching models for provider:', providerName, err)
      setModels(prev => ({ ...prev, [providerId]: [] }))
    } finally {
      setLoadingModels(prev => ({ ...prev, [providerId]: false }))
    }
  }

  const getModelsForProvider = (providerId: string) => {
    return models[providerId] || []
  }

  const isModelDisabled = (agent: "agent1" | "agent2", modelName: string) => {
    return (disabledModelsByAgent[agent] || []).includes(modelName)
  }

  const handleAgentChange = (agent: "agent1" | "agent2", field: string, value: any) => {
    const updatedAgent = { ...data[agent], [field]: value }

    // Reset model if provider changes and fetch new models
    if (field === "provider") {
      updatedAgent.model = ""

      // Avoid refetch + flicker if models for this provider are already loaded
      const existingModels = getModelsForProvider(value)

      if (!existingModels || existingModels.length === 0) {
        // Fetch models for the selected provider only when not cached
        const selectedProvider = providers.find(p => p.id === value)
        if (selectedProvider) {
          fetchModelsForProvider(value, selectedProvider.originalName || selectedProvider.name)
        }
      }
    }

    // Note: When field === "model", value is now the model name string (not ID)
    const newData = { ...data, [agent]: updatedAgent }
    onChange(newData)
  }

  const handleSubmitAgents = async () => {
    // Store data locally without API call - will be submitted in final submission
    // No API call needed here - data is already being stored via onChange
  }

  const getProviderName = (providerId: string) => {
    const provider = providers.find((p) => p.id === providerId)
    return provider ? provider.name : ""
  }

  const getModelName = (providerId: string, modelId: string) => {
    const provider = providers.find((p: any) => p.id === providerId)
    if (!provider) return ""
    const model = provider.models.find((m: { id: string }) => m.id === modelId)
    return model ? model.name : ""
  }

  // Show skeletons while a cost-estimate request is in flight (per-job
  // mode), the prejob useQuery is fetching, or the segment debounce is
  // pending — but only once both agents have been picked, since the
  // cost block is hidden entirely before that.
  const isCostLoading =
    hasBothAgentsPicked &&
    (jobId
      ? isPerJobFetching
      : isPrejobFetching || isSegmentDebouncePending)

  const CostSkeleton = ({ large = false }: { large?: boolean }) => (
    <div className="flex flex-col gap-[10px]">
      <span className="px-1 text-[12px] font-normal text-[#526279]">Cost</span>
      <div
        className={`mx-1 animate-pulse rounded bg-[rgba(8,31,64,0.08)] ${
          large ? "h-[22px] w-[110px]" : "h-[20px] w-[80px]"
        }`}
      />
    </div>
  )

  return (
    <div className="space-y-4">
      {/* Loading State */}
      {loading && (
        <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
          <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
            <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">
              AI Configuration
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4 p-[16px]">
            <div className="animate-pulse">
              <div className="h-4 bg-gray-200 rounded w-1/4 mb-2"></div>
              <div className="h-10 bg-gray-200 rounded"></div>
            </div>
            <div className="animate-pulse">
              <div className="h-4 bg-gray-200 rounded w-1/4 mb-2"></div>
              <div className="h-10 bg-gray-200 rounded"></div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Error State */}
      {error && (
        <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
          <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
            <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">
              AI Configuration
            </CardTitle>
          </CardHeader>
          <CardContent className="p-[16px]">
          <div className="rounded-[8px] border border-red-200 bg-red-50 p-4">
            <p className="text-red-600 text-sm">{error}</p>
            <button
              onClick={fetchProviders}
              className="mt-2 px-3 py-1 bg-red-600 text-white text-xs rounded hover:bg-red-700"
            >
              Retry
            </button>
          </div>
          </CardContent>
        </Card>
      )}

      {/* Main Content */}
      {!loading && !error && (
        <>
          {/* Agent 1 Configuration */}
          {visibleAgents.includes("agent1") && (
          <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
            <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
              <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">
                Agent 1 - Initial LQA Pass
              </CardTitle>
              <p className="mt-1 text-[12px] text-[#526279]">Configure the first agent for initial language quality assessment</p>
            </CardHeader>
            <CardContent className="space-y-4 p-[16px]">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">Provider *</Label>
                  <Select value={data.agent1.provider} onValueChange={(value) => handleAgentChange("agent1", "provider", value)}>
                    <SelectTrigger className="mt-1 h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                      <SelectValue placeholder="Select AI provider" />
                    </SelectTrigger>
                    <SelectContent>
                      {providers.length > 0 ? (
                        providers.map((provider) => (
                          <SelectItem key={provider.id} value={provider.id}>
                            {provider.name}
                          </SelectItem>
                        ))
                      ) : (
                        <div className="px-3 py-2 text-sm text-gray-500">
                          No providers available
                        </div>
                      )}
                    </SelectContent>
                  </Select>
                </div>

                <div>
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">Model *</Label>
                  <Select
                    value={data.agent1.model}
                    onValueChange={(value) => handleAgentChange("agent1", "model", value)}
                    disabled={!data.agent1.provider || loadingModels[data.agent1.provider]}
                  >
                    <SelectTrigger className="mt-1 h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                      <SelectValue placeholder={
                        loadingModels[data.agent1.provider]
                          ? "Loading models..."
                          : "Select model"
                      } />
                    </SelectTrigger>
                    <SelectContent>
                      {loadingModels[data.agent1.provider] ? (
                        <div className="px-3 py-2 text-sm text-gray-500">
                          Loading models...
                        </div>
                      ) : getModelsForProvider(data.agent1.provider).length > 0 ? (
                        getModelsForProvider(data.agent1.provider).map((model: any) => (
                          <SelectItem
                            key={model.id}
                            value={model.name}
                            disabled={isModelDisabled("agent1", model.name)}
                          >
                            {model.name}
                          </SelectItem>
                        ))
                      ) : (
                        <div className="px-3 py-2 text-sm text-gray-500">
                          No models available for this provider
                        </div>
                      )}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              {showPricing && (
                isCostLoading ? (
                  <CostSkeleton />
                ) : costEstimate ? (
                  <div className="flex flex-col gap-[10px]">
                    <span className="px-1 text-[12px] font-normal text-[#526279]">Cost</span>
                    <span className="px-1 text-[15px] font-semibold text-[rgba(8,31,64,0.9)]">
                      ${costEstimate.agent1.estimated_cost.toFixed(2)}
                    </span>
                  </div>
                ) : null
              )}

            </CardContent>
          </Card>
          )}

          {/* Agent 2 Configuration */}
          {visibleAgents.includes("agent2") && (
          <Card className="overflow-hidden rounded-[16px] border border-[#f0f2f4] bg-white shadow-none">
            <CardHeader className="border-b border-[rgba(8,31,64,0.05)] bg-white px-[16px] py-[14px]">
              <CardTitle className="text-[13px] font-medium leading-normal text-[#081f40]">
                Agent 2 - Reviewer
              </CardTitle>
              <p className="mt-1 text-[12px] text-[#526279]">Configure the second agent for review and validation</p>
            </CardHeader>
            <CardContent className="space-y-4 p-[16px]">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">Provider *</Label>
                  <Select value={data.agent2.provider} onValueChange={(value) => handleAgentChange("agent2", "provider", value)}>
                    <SelectTrigger className="mt-1 h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                      <SelectValue placeholder="Select AI provider" />
                    </SelectTrigger>
                    <SelectContent>
                      {providers.length > 0 ? (
                        providers.map((provider) => (
                          <SelectItem key={provider.id} value={provider.id}>
                            {provider.name}
                          </SelectItem>
                        ))
                      ) : (
                        <div className="px-3 py-2 text-sm text-gray-500">
                          No providers available
                        </div>
                      )}
                    </SelectContent>
                  </Select>
                </div>

                <div>
                  <Label className="px-[2px] text-[12px] font-medium tracking-[0.14px] text-[#526279]">Model *</Label>
                  <Select
                    value={data.agent2.model}
                    onValueChange={(value) => handleAgentChange("agent2", "model", value)}
                    disabled={!data.agent2.provider || loadingModels[data.agent2.provider]}
                  >
                    <SelectTrigger className="mt-1 h-9 rounded-[8px] border-[#ececee] bg-white px-[10px] text-[13px] text-[#081f40] data-[placeholder]:text-[#818d9d]">
                      <SelectValue placeholder={
                        loadingModels[data.agent2.provider]
                          ? "Loading models..."
                          : "Select model"
                      } />
                    </SelectTrigger>
                    <SelectContent>
                      {loadingModels[data.agent2.provider] ? (
                        <div className="px-3 py-2 text-sm text-gray-500">
                          Loading models...
                        </div>
                      ) : getModelsForProvider(data.agent2.provider).length > 0 ? (
                        getModelsForProvider(data.agent2.provider).map((model: any) => (
                          <SelectItem
                            key={model.id}
                            value={model.name}
                            disabled={isModelDisabled("agent2", model.name)}
                          >
                            {model.name}
                          </SelectItem>
                        ))
                      ) : (
                        <div className="px-3 py-2 text-sm text-gray-500">
                          No models available for this provider
                        </div>
                      )}
                    </SelectContent>
                  </Select>
                </div>
              </div>

              {showPricing && (
                isCostLoading ? (
                  <CostSkeleton />
                ) : costEstimate ? (
                  <div className="flex flex-col gap-[10px]">
                    <span className="px-1 text-[12px] font-normal text-[#526279]">Cost</span>
                    <span className="px-1 text-[15px] font-semibold text-[rgba(8,31,64,0.9)]">
                      ${costEstimate.agent2.estimated_cost.toFixed(2)}
                    </span>
                  </div>
                ) : null
              )}

            </CardContent>
          </Card>
          )}

          {/* Total estimated cost */}
          {showPricing && (
            isCostLoading ? (
              <div className="flex flex-col gap-[10px] rounded-[14px] bg-[#f0f6ff] p-4">
                <span className="px-1 text-[12px] font-normal text-[#081f40]">
                  Total estimated cost
                </span>
                <div className="mx-1 h-[24px] w-[140px] animate-pulse rounded bg-[rgba(8,31,64,0.1)]" />
                <div className="mx-1 h-[16px] w-[160px] animate-pulse rounded bg-[rgba(8,31,64,0.08)]" />
              </div>
            ) : costEstimate ? (
              <div className="flex flex-col gap-[10px] rounded-[14px] bg-[#f0f6ff] p-4">
                <span className="px-1 text-[12px] font-normal text-[#081f40]">
                  Total estimated cost
                </span>
                <span className="px-1 text-[17px] font-semibold text-[#081f40]">
                  ${costEstimate.combined_total_cost.toFixed(2)}
                </span>
                <span className="px-1 text-[12px] font-normal text-[#081f40]">
                  Based on {costEstimate.total_words.toLocaleString()} words
                </span>
              </div>
            ) : null
          )}

        </>
      )}


    </div>
  )
}
