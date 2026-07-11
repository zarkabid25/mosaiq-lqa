import type { Metadata } from "next";
import { CompletedJobDetails } from "@/components/dashboard/completed-job-details";

export const metadata: Metadata = {
  title: "Completed Job",
};

export default function CompletedJobPage() {
  return <CompletedJobDetails />;
}
