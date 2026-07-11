"use client";

import { useZodForm } from "@/hooks/use-zod-form";
import { forgotPasswordSchema } from "@/utils/schema";
import { ForgotPasswordValues } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/utils/cn";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, LoaderCircle } from "lucide-react";
import { useForgotPassword } from "@/hooks/use-forgot-password";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";

export function ForgotPasswordForm() {
  const [isSubmitted, setIsSubmitted] = useState(false);
  const [email, setEmail] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();
  const { mutate: sendForgotPassword, isPending } = useForgotPassword({
    onSuccess: () => {
      setIsSubmitted(true);
    },
  });

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useZodForm(forgotPasswordSchema, {
    defaultValues: {
      email: "",
    },
  });

  const onSubmit = (data: ForgotPasswordValues) => {
    setEmail(data.email);
    sendForgotPassword({ email: data.email });
  };

  const handleResend = () => {
    if (!email) return;
    sendForgotPassword({ email });
  };

  useEffect(() => {
    sectionStaggerIn(containerRef.current, reducedMotion);
  }, [reducedMotion, isSubmitted]);

  if (isSubmitted) {
    return (
      <div
        ref={containerRef}
        className="motion-fade-in w-full max-w-[440px] space-y-8 bg-white p-6 text-center"
      >
        <div className="space-y-4" data-motion-item>
          <div className="mx-auto flex h-16 w-16 items-center justify-center rounded-full bg-slate-50">
            <svg
              className="h-8 w-8 text-[#1FAA73]"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
              xmlns="http://www.w3.org/2000/svg"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth={2}
                d="M3 8l7.89 5.26a2 2 0 002.22 0L21 8M5 19h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z"
              />
            </svg>
          </div>
          <div className="space-y-2">
            <h1 className="text-3xl font-bold tracking-tight text-[#0f172a]">
              Check your email
            </h1>
            <p className="text-sm text-slate-500">
              We&apos;ve sent a password reset link to{" "}
              <span className="font-semibold text-[#0f172a]">{email}</span>
            </p>
          </div>
        </div>

        <div className="space-y-4" data-motion-item>
          <Button
            onClick={handleResend}
            disabled={isPending}
            aria-busy={isPending}
            className="h-12 w-full rounded-xl bg-[#1FAA73] text-base font-medium text-white shadow-none hover:bg-[#1d9f6a]"
          >
            {isPending ? (
              <>
                <LoaderCircle className="h-4 w-4 animate-spin" />
                <span>Sending...</span>
              </>
            ) : (
              "Resend email"
            )}
          </Button>
          <Link
            href="/vendor/sign-in"
            className="flex items-center justify-center gap-2 text-sm font-semibold text-slate-500 transition-colors hover:text-[#0f172a]"
          >
            <ChevronLeft className="h-4 w-4" />
            Back to Sign In
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="motion-fade-in w-full max-w-[440px] space-y-8 bg-white p-6"
    >
      <div className="space-y-2 text-left" data-motion-item>
        <h1 className="text-3xl font-bold tracking-tight text-[#0f172a]">
          Forget Password
        </h1>
        <p className="text-sm text-slate-500">
          No worries, we&apos;ll send you reset instructions.
        </p>
      </div>

      <form
        onSubmit={handleSubmit(onSubmit)}
        className="space-y-6"
        data-motion-item
      >
        <div className="space-y-2">
          <Label
            htmlFor="email"
            className="text-sm font-semibold text-[#333333]"
          >
            Email
          </Label>
          <Input
            id="email"
            type="email"
            placeholder="Enter your email"
            aria-invalid={!!errors.email}
            {...register("email")}
            className={cn(
              "h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus-visible:ring-0",
              errors.email
                ? "border-red-500 focus-visible:border-red-500"
                : "focus-visible:border-[#1FAA73]"
            )}
          />
          {errors.email && (
            <p className="text-xs text-red-500">{errors.email.message}</p>
          )}
        </div>

        <Button
          type="submit"
          disabled={isPending}
          aria-busy={isPending}
          className="h-12 w-full rounded-xl bg-[#1FAA73] text-base font-medium text-white shadow-none hover:bg-[#1d9f6a]"
        >
          {isPending ? (
            <>
              <LoaderCircle className="h-4 w-4 animate-spin" />
              <span>Sending...</span>
            </>
          ) : (
            "Forget Password"
          )}
        </Button>

        <Link
          href="/vendor/sign-in"
          className="flex items-center justify-center gap-2 text-sm font-semibold text-slate-500 transition-colors hover:text-[#0f172a]"
        >
          <ChevronLeft className="h-4 w-4" />
          Back to Sign In
        </Link>
      </form>
    </div>
  );
}
