"use client";

import { useState, Suspense } from "react";
import { useRouter } from "next/navigation";
import { NavBar } from "@/components/layout/nav-bar";
import { SetupPasswordForm } from "@/components/setup-password/setup-password-form";
import { WorkspaceReady } from "@/components/setup-password/workspace-ready";

function SetupPasswordContent() {
  const [isSuccess, setIsSuccess] = useState(false);
  const router = useRouter();

  const handleContinue = () => {
    router.push("/vendor/sign-in");
  };

  return (
    <>
      {!isSuccess ? (
        <SetupPasswordForm onSuccess={() => setIsSuccess(true)} />
      ) : (
        <WorkspaceReady onContinue={handleContinue} />
      )}
    </>
  );
}

export default function SetupPasswordPage() {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <NavBar isAuthenticated={false} />
      <main className="flex flex-1 items-center justify-center p-4">
        <Suspense fallback={<div className="text-slate-500">Loading...</div>}>
          <SetupPasswordContent />
        </Suspense>
      </main>
    </div>
  );
}
