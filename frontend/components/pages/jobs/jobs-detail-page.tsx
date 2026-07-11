"use client";

// React imports
import { useEffect, useState } from "react";

// Next.js imports
import { useParams, useRouter, useSearchParams } from "next/navigation";

// Internal context imports
import { useAppDispatch } from '@/store/hooks'
import { setTitle } from '@/store/features/title/titleSlice'

// Internal component imports
import { JobDetailPage } from "@/components/job-detail-page";

// Services
import { getJobFileDetails } from "@/services/jobService";

// Types
interface Job {
  id: string;
  name: string;
  language: string;
  stages: any[];
  status: "pending" | "in-progress" | "review" | "completed" | "on-hold";
  progress: number;
}

type FileDetails = {
  job_id: number;
  job_name?: string;
  created_at?: string;
  total_segments: number;
  total_words: number;
  total_file_segments: number;
  total_file_words: number;
  source_language: string;
  target_language: string;
  project_id?: number;
  project_name?: string;
};

const JobDetailPageWrapper = () => {
  const { id } = useParams();
  const searchParams = useSearchParams();
  const isMqmDemoJob = searchParams?.get("job") === "mqm";
  const dispatch = useAppDispatch();
  const router = useRouter();
  const [job, setJob] = useState<Job | null>(null);
  const [initialFileDetails, setInitialFileDetails] = useState<FileDetails | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchJob = async () => {
      try {
        const response = await getJobFileDetails(Number(id));

        if (response.success && response.data) {
          const data = response.data;
          setInitialFileDetails(data);
          const jobData: Job = {
            id: id as string,
            name: data.job_name || `Job #${id}`,
            language: data.target_language || "",
            stages: [],
            status: "in-progress",
            progress: 0,
          };
          setJob(jobData);
          dispatch(setTitle(`Job: ${jobData.name}`));
        } else {
          setInitialFileDetails(null);
          const fallbackJob: Job = {
            id: id as string,
            name: `Job #${id}`,
            language: "",
            stages: [],
            status: "in-progress",
            progress: 0,
          };
          setJob(fallbackJob);
          dispatch(setTitle("Job Details"));
        }
      } catch (error) {
        console.error("Error fetching job:", error);
        setInitialFileDetails(null);
        const fallbackJob: Job = {
          id: id as string,
          name: `Job #${id}`,
          language: "",
          stages: [],
          status: "in-progress",
          progress: 0,
        };
        setJob(fallbackJob);
        dispatch(setTitle("Job Details"));
      } finally {
        setLoading(false);
      }
    };

    if (id) {
      fetchJob();
    }
  }, [id, dispatch]);

  const handleBack = () => {
    router.back();
  };

  if (!job && !loading) {
    return (
      <div className="flex items-center justify-center min-h-screen">
        Job not found
      </div>
    );
  }

  const displayJob: Job = job ?? {
    id: (id as string) ?? "",
    name: "Loading...",
    language: "",
    stages: [],
    status: "in-progress",
    progress: 0,
  };

  return (
    <JobDetailPage
      job={displayJob}
      onBack={handleBack}
      initialFileDetails={job ? initialFileDetails : undefined}
      skipFileDetailsFetch={true}
      isMqmDemoJob={isMqmDemoJob}
    />
  );
};

export default JobDetailPageWrapper;
