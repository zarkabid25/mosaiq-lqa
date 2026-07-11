"use client"

import { useState, useEffect } from "react"
import { Button } from "@/components/ui/button"
import { ChevronLeft, ChevronRight, FileText, Database, Palette, Bot, Users } from "lucide-react"
import { JobDetailsStep } from "@/components/job-creation/job-details-step"
import { TermBaseStep } from "@/components/job-creation/term-base-step"
import { StyleGuideStep } from "@/components/job-creation/style-guide-step"
import { WorkflowStep } from "@/components/job-creation/humans-config-step"
import { ChooseModelsStep } from "@/components/job-creation/choose-models-step"
// import { AppSidebar } from "@/components/app-sidebar"
import { StepNavigation } from "@/components/job-creation/step-navigation"
import { updateJobSourceFile, updateJobTermBaseConfig, createAiJob, updateTermBaseTerms, uploadDocumentsBulkV2 } from "@/services/jobService" // or correct path
// import { Alert, AlertDescription } from "@/components/ui/alert"
// import { X, AlertCircle, Loader2 } from "lucide-react"
// import { getErrorMessage } from "@/lib/errorUtils"
import { useParams } from 'next/navigation'
import { useAppDispatch } from '@/store/hooks'
import { setTitle } from '@/store/features/title/titleSlice'
import { getJobDetails } from '@/services/jobService' // Adjust the import path as necessary
import  { JobDetailsResponse , JobProject, Job } from "@/services/jobService"
import { toast } from '@/lib/toast'
import { getProject, Project } from "@/services/projectService"


interface JobCreationFlowProps {
  // project: JobProject | null
  job : Job | null
}


const stepNumberMap = {
  basic_step: 0,
  upload_src_file: 1,
  term_base_step: 2,
  style_guide_step: 3,
  prompt_step: 4,
  filter_step: 5,
  pipeline_step: 6,
}

function JobCreationFlow({ job }: JobCreationFlowProps) {
  // console.debug("JobCreationFlow job:", job)
  const [currentStep, setCurrentStep] = useState(
    job?.current_step ? stepNumberMap[job.current_step as keyof typeof stepNumberMap] : 0
  )
  // console.debug("JobCreationFlow currentStep:", currentStep)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [project, setProject] = useState<Project | null>(null)

  const [formData, setFormData] = useState<any>({
    // Step 1: Job Details
    jobName: job?.name || "",
    sourceLanguage: job?.source_language || "",
    targetLanguage: job?.target_language || "",

    // Step 2: File Upload
    file: null as File | null,
    sourceColumn: "",
    targetColumn: "",
    includeHiddenRows: false,
    excludeLocked: false,
    headers: [] as string[],
    uploadedFileId: (job as any)?.file_upload_id ?? undefined,

    // Step 3: Term Base
    termBase: {
      isActive: false,
      file: null as File | null,
      sourceHeader: "",
      targetHeader: "",
      fuzzyScore: 75,
      minimumFuzzyLength: 5,
      headers: [] as string[],
      selectedTemplate: "",
      selectedTermBase: "",
      uploadedFileId: undefined as number | undefined,
      customName: "",
    },

    // Step 4: Style Guide
    styleGuide: {
      files: [] as File[],
      styleGuidePrompt: "",
      selectedTemplate: "",
      isGenerating: false,
    },

    // Step 5: Choose Models
    models: {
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
    },

    // Step 5: Humans Config
    humans: {
      translator: "",
      reviewer: "",
    },
  })

  const steps = [
    {
      title: "Job Details",
      subtitle: "Basic job information",
      icon: FileText,
      component: JobDetailsStep,
    },
    {
      title: "Term Base",
      subtitle: "Configure terminology",
      icon: Database,
      component: TermBaseStep,
    },
    {
      title: "Style Guide",
      subtitle: "Define style requirements",
      icon: Palette,
      component: StyleGuideStep,
    },
    {
      title: "Human Config",
      subtitle: "Configure human review",
      icon: Users,
      component: WorkflowStep,
    },
    {
      title: "AI Configuration",
      subtitle: "Configure AI agents",
      icon: Bot,
      component: ChooseModelsStep,
    },
  ]

  useEffect(() => {
    const projectId = job?.project?.id
    if (!projectId) return

    let isMounted = true
    getProject(projectId)
      .then((projectData) => {
        if (isMounted) setProject(projectData)
      })
      .catch((err) => {
        console.error("Failed to load project for job draft:", err)
      })
    return () => {
      isMounted = false
    }
  }, [job?.project?.id])

  const isStepValid = (step: number) => {
    switch (step) {
      case 0:
        return (
          formData.jobName &&
          formData.sourceLanguage &&
          formData.targetLanguage &&
          formData.uploadedFileId
        )
      case 1:
        if (!formData.termBase.isActive) return true
        return formData.termBase.file && formData.termBase.sourceHeader && formData.termBase.targetHeader
      case 2:
        return true // Style Guide is always valid for now
      case 3:
        return formData.humans.translator && formData.humans.reviewer
      case 4:
        return (
          formData.models.agent1.provider &&
          formData.models.agent1.model &&
          formData.models.agent2.provider &&
          formData.models.agent2.model
        )
      default:
        return false
    }
  }



  const handleNext = async () => {
    if (currentStep < steps.length - 1) {
      setCurrentStep(currentStep + 1)
    } else {
      // Final step - submit all data
      await handleFinalSubmission()
    }
  }

  const handleFinalSubmission = async () => {
    if (!isStepValid(currentStep)) return

    try {
      setIsSubmitting(true)
      setSubmitError(null)

      const jobId = job?.id as number

      // 1. Source file upload happens in JobDetailsStep so the user sees progress.
      let sourceFileId: number | undefined = formData.uploadedFileId
      if (!sourceFileId && formData.file) {
        throw new Error("Please wait for the source file upload to finish before creating the job.")
      }

      // 2. Update job source file if file was uploaded
      if (sourceFileId) {
        const sourceFilePayload = {
          file: sourceFileId,
          name: formData.file?.name || "source-file",
          src_column: formData.sourceColumn,
          trg_column: formData.targetColumn,
          is_include_hidden_rows: !!formData.includeHiddenRows,
          job: jobId,
        }
        await updateJobSourceFile(sourceFilePayload)
      }

      // 3. Upload term base file if active and call save glossary API
      let termBaseId: number | undefined
      if (formData.termBase.isActive && formData.termBase.file) {
        const bulkRes = await uploadDocumentsBulkV2([formData.termBase.file])
        const fileResult = bulkRes?.files?.[0]

        if (!fileResult || fileResult.parse_status === "failed" || fileResult.error || fileResult.id == null) {
          const code = fileResult?.error?.error_code ?? "PARSE_ERROR"
          const message = fileResult?.error?.message ?? "Failed to upload term base file."
          toast.error(`${code}: ${message}`)
          throw new Error(`Term base upload failed: ${message}`)
        }

        const termBaseFileId = fileResult.id

        if (termBaseFileId && formData.termBase.sourceHeader && formData.termBase.targetHeader) {
          // Call save glossary API with is_saved: false to get term_base_id
          console.log('Calling updateTermBaseTerms with is_saved: false')
          const saveGlossaryPayload = {
            term_base_id: termBaseFileId,
            name: formData.termBase.customName || formData.termBase.file?.name || "term-base", // ✅ Include name from input field
            src_header: formData.termBase.sourceHeader,
            trg_header: formData.termBase.targetHeader,
            is_saved: false
          }
          console.log('Save glossary payload:', saveGlossaryPayload)
          const saveResponse = await updateTermBaseTerms(saveGlossaryPayload)
          console.log('Save glossary response:', saveResponse)
          
          // Show success toast for glossary save
          toast.success("Glossary saved successfully!")
          
          // Extract term_base_id from response
          termBaseId = saveResponse?.data?.term_base_id || saveResponse?.term_base_id || termBaseFileId
          console.log('Extracted term_base_id for job creation:', termBaseId)
        }
      }

      // 4. Update term base configuration
      // Priority: if an existing termbase is selected, send its id; otherwise if a new file was uploaded, send file + headers
      if (formData.termBase.selectedTermBase) {
        const selectedId = Number(formData.termBase.selectedTermBase)
        if (!Number.isNaN(selectedId)) {
          const termBasePayload = { term_base_id: selectedId }
          console.log('Selected termbase payload being sent:', termBasePayload)
          await updateJobTermBaseConfig(jobId, termBasePayload)
          termBaseId = selectedId
        }
      } else if (termBaseId) {
        // Use the term_base_id we got from the save glossary API
        const termBasePayload = { term_base_id: termBaseId }
        console.log('Using term_base_id from save glossary API:', termBasePayload)
        await updateJobTermBaseConfig(jobId, termBasePayload)
      } else if (!formData.termBase.isActive) {
        // If term base is not enabled, send skip_term_base
        const termBasePayload = { skip_term_base: true }
        console.log('Skipping term base, payload being sent:', termBasePayload)
        await updateJobTermBaseConfig(jobId, termBasePayload)
      }

      // 5. Create AI job with models
      const aiJobPayload = {
        agent1: {
          provider: formData.models.agent1.provider,
          model: formData.models.agent1.model,
          temperature: formData.models.agent1.temperature,
          batch_size: formData.models.agent1.batchSize,
        },
        agent2: {
          provider: formData.models.agent2.provider,
          model: formData.models.agent2.model,
          temperature: formData.models.agent2.temperature,
          batch_size: formData.models.agent2.batchSize,
        },
      }
      await createAiJob(jobId, {
        agent1: {
          provider: aiJobPayload.agent1.provider,
          model: aiJobPayload.agent1.model,
          temperature: aiJobPayload.agent1.temperature,
          batchSize: aiJobPayload.agent1.batch_size,
        },
        agent2: {
          provider: aiJobPayload.agent2.provider,
          model: aiJobPayload.agent2.model,
          temperature: aiJobPayload.agent2.temperature,
          batchSize: aiJobPayload.agent2.batch_size,
        },
      })

      // Success - redirect to project page
      // const router = useRouter()
      // router.push(`/projects/${job?.project?.id}`)
      
    } catch (error) {
      let userFriendlyMessage = "An unexpected error occurred. Please try again."
      
      if (error && typeof error === 'object') {
        const errorObj = error as any
        
        if (errorObj?.payload?.error?.details) {
          const errorDetails = errorObj.payload.error.details
          const errorMessage = errorObj.payload.message
          
          if (errorDetails?.missing_fields && Array.isArray(errorDetails.missing_fields)) {
            const missingFields = errorDetails.missing_fields.join(', ')
            userFriendlyMessage = `❌ Missing Required Fields\n\nPlease fill in the following required fields: ${missingFields}`
          } else if (errorMessage) {
            userFriendlyMessage = `❌ Job Creation Failed\n\n${errorMessage}`
          }
        } else if (errorObj.message) {
          userFriendlyMessage = `❌ Job Creation Failed\n\n${errorObj.message}`
        }
      }
      
      setSubmitError(userFriendlyMessage)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleBack = () => {
    if (currentStep > 0) {
      setCurrentStep(currentStep - 1)
    }
  }

  const updateFormData = (stepData: any) => {
    if (currentStep === 1) {
      // Check if termbase selection includes auto-set language information
      if (stepData._autoSetLanguages) {
        const { sourceLanguageId, targetLanguageId } = stepData._autoSetLanguages;
        // Remove the _autoSetLanguages from stepData to avoid storing it
        const { _autoSetLanguages, ...cleanStepData } = stepData;
        
        setFormData({ 
          ...formData, 
          termBase: cleanStepData,
          // Auto-set the source and target languages from the selected termbase
          sourceLanguage: sourceLanguageId,
          targetLanguage: targetLanguageId
        });
      } else {
        setFormData({ ...formData, termBase: stepData });
      }
    } else if (currentStep === 2) {
      setFormData({ ...formData, styleGuide: stepData })
    } else if (currentStep === 3) {
      setFormData({ ...formData, humans: stepData })
    } else if (currentStep === 4) {
      setFormData({ ...formData, models: stepData })
    } else {
      setFormData({ ...formData, ...stepData })
    }
  }

  const getStepData = () => {
    switch (currentStep) {
      case 1:
        return {
          ...formData.termBase,
          jobSourceLanguageId: formData.sourceLanguage,
          jobTargetLanguageId: formData.targetLanguage,
        }
      case 2:
        return {
          ...formData.styleGuide,
          jobSourceLanguageId: formData.sourceLanguage,
          jobTargetLanguageId: formData.targetLanguage,
        }
      case 3:
        return formData.humans
      case 4:
        return formData.models
      default:
        return formData
    }
  }

  const handleStepClick = (stepIndex: number) => {
    // Allow navigation to completed steps or current step
    // Users can navigate back to any previous step to review or modify
    if (stepIndex <= currentStep) {
      setCurrentStep(stepIndex)
    }
  }

  const CurrentStepComponent = steps[currentStep].component

  return (
    <div className="flex h-screen bg-gray-50">
      <StepNavigation 
        currentStep={currentStep} 
        steps={steps} 
        onStepClick={handleStepClick}
      />
      <div className="flex-1 flex flex-col">
        <main className="flex-1 p-4 overflow-auto">
          <div className="max-w-3xl">

        
            {submitError && (
  <div className="bg-red-50 border border-red-400 text-red-700 px-4 py-3 rounded mb-4 shadow-sm">
    {submitError && (
      <ul className="mt-2 pl-4 list-disc text-xs text-red-700">
        {Object.entries(submitError).map(([field, errors]: [string, any]) => (
          <li key={field}>
            <span className="font-semibold capitalize">{field.replace(/_/g, " ")}:</span>{" "}
            {Array.isArray(errors) ? errors.join(", ") : String(errors)}
            <span className="block text-gray-600 mt-1">
              {field === "name" && "Please choose a different job name. Job names must be unique."}
            </span>
          </li>
        ))}
      </ul>
    )}
  </div>
)}

            {/* Step Content */}
            <div className="mb-6">
              <CurrentStepComponent
                data={getStepData()}
                onChange={updateFormData}
                jobId={job.id}
                projectId={job?.project?.id}
                project={project || undefined}
              />
            </div>

            {/* Navigation Buttons */}
            <div className="flex justify-between items-center pt-4 border-t border-gray-200">
              <Button
                variant="outline"
                onClick={handleBack}
                disabled={currentStep === 0}
                className="flex items-center gap-2 bg-transparent h-8 rounded-md"
              >
                <ChevronLeft className="w-4 h-4" />
                Previous
              </Button>

              <div className="flex items-center gap-3">
                <span className="text-xs text-gray-500">
                  {currentStep + 1} of {steps.length} steps completed
                </span>
                <Button
                  onClick={handleNext}
                  disabled={!isStepValid(currentStep)}
                  className="bg-[#00ab7d] hover:bg-[#00ab7d] flex items-center gap-2 h-8 rounded-md"
                >
                  {currentStep === steps.length - 1 ? "Create Job" : "Next"}
                  {currentStep < steps.length - 1 && <ChevronRight className="w-4 h-4" />}
                </Button>
              </div>
            </div>
          </div>
        </main>
      </div>
    </div>
  )
}



const Page = () => {
    const params = useParams();
    const dispatch = useAppDispatch();
    const [job, setJob] = useState<JobDetailsResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        dispatch(setTitle("Project Details"));
    }, [dispatch]);

    useEffect(() => {
        async function fetchJob() {
            setLoading(true);
            setError(null);
            try {
                const jobData = await getJobDetails(parseInt(params.jobId as string));
                setJob(jobData || null);
            } catch (err) {
                setError("Failed to load job details");
            } finally {
                setLoading(false);
            }
        }
        if (params?.jobId) fetchJob();
    }, [params?.jobId]);

    return (
      job ? (
        <JobCreationFlow job={job?.data ?? null}  />
      ) : (
        <div>No job data available</div>
      )
    );
}
export default Page;
