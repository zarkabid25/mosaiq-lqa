import type { Metadata } from "next";
import { NavBar } from "@/components/layout/nav-bar";
import { ForgotPasswordForm } from "@/components/forgot-password/forgot-password-form";

export const metadata: Metadata = {
  title: "Forgot Password",
};

export default function ForgotPasswordPage() {
  return (
    <div className="relative flex min-h-screen flex-col bg-white">
      <NavBar isAuthenticated={false} />
      <main className="flex flex-1 items-center justify-center p-4">
        <ForgotPasswordForm />
      </main>
      <div className="absolute bottom-5 left-1/2 -translate-x-1/2 text-center text-[10px] text-[rgba(8,31,64,0.5)]">
        © 2026 MosAIQ LQA. All rights reserved.
      </div>
    </div>
  );
}
