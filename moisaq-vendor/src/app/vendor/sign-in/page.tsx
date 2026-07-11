import type { Metadata } from "next";
import { NavBar } from "@/components/layout/nav-bar";
import { SignInForm } from "@/components/sign-in/sign-in-form";

export const metadata: Metadata = {
  title: "Sign In",
};

export default function SignInPage() {
  return (
    <div className="relative flex min-h-screen flex-col bg-white">
      <NavBar isAuthenticated={false} />
      <main className="flex flex-1 items-center justify-center p-4">
        <SignInForm />
      </main>
      <div className="absolute bottom-5 left-1/2 -translate-x-1/2 text-center text-[10px] text-[rgba(8,31,64,0.5)]">
        © 2026 MosAIQ LQA. All rights reserved.
      </div>
    </div>
  );
}
