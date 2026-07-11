"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { LoaderCircle } from "lucide-react";
import AppLogo from "@/assets/app-logo";
import { useZodForm } from "@/hooks/use-zod-form";
import { useResetPassword } from "@/hooks/use-reset-password";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/utils/cn";
import { resetPasswordSchema } from "@/utils/schema";
import type { ResetPasswordValues } from "@/types";
import { toast } from "sonner";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";

export function ResetPasswordForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const token = searchParams.get("token") || "";
  const containerRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useZodForm(resetPasswordSchema, {
    defaultValues: {
      password: "",
      confirmPassword: "",
    },
  });

  const resetPasswordMutation = useResetPassword({
    onSuccess: () => {
      setTimeout(() => {
        router.push("/vendor/sign-in");
      }, 1500);
    },
  });

  const onSubmit = async (data: ResetPasswordValues) => {
    if (!token) {
      toast.error("Invalid or missing token");
      return;
    }

    await resetPasswordMutation.mutateAsync({
      token,
      password: data.password,
    });
  };

  useEffect(() => {
    sectionStaggerIn(containerRef.current, reducedMotion);
  }, [reducedMotion]);

  return (
    <div className="flex min-h-screen flex-col bg-white">
      <nav className="flex h-[56px] w-full items-center justify-between border-b border-[#081F400F] bg-white px-5 py-3">
        <Link
          href="/vendor/sign-in"
          aria-label="Go to login page"
          className="inline-flex"
        >
          <AppLogo className="block h-[19px] w-[74px]" />
        </Link>
      </nav>

      <main className="flex flex-1 items-center justify-center p-4">
        <div
          ref={containerRef}
          className="motion-fade-in w-full max-w-[440px] space-y-6 bg-white p-6"
        >
          <div className="space-y-2 text-left" data-motion-item>
            <h1 className="text-2xl font-bold tracking-tight text-[#333333]">
              Reset your password
            </h1>
            <p className="text-sm font-normal text-[#666666]">
              Set a new password to regain access to your workspace.
            </p>
          </div>

          {!token && (
            <div
              className="rounded-lg bg-amber-50 p-4 text-sm text-amber-600"
              data-motion-item
            >
              Invalid or missing reset token. Please check your email and try
              again.
            </div>
          )}

          <form
            onSubmit={handleSubmit(onSubmit)}
            className="space-y-5"
            data-motion-item
          >
            <div className="space-y-2">
              <Label
                htmlFor="password"
                className="text-sm font-semibold text-[#333333]"
              >
                Password
              </Label>
              <Input
                id="password"
                type="password"
                disabled={resetPasswordMutation.isPending}
                placeholder="Enter your password"
                aria-invalid={!!errors.password}
                {...register("password")}
                className={cn(
                  "h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus-visible:ring-0",
                  errors.password
                    ? "border-red-500 focus-visible:border-red-500"
                    : "focus-visible:border-[#1FAA73]"
                )}
              />
              {errors.password && (
                <p className="text-xs text-red-500">
                  {errors.password.message}
                </p>
              )}
            </div>

            <div className="space-y-2">
              <Label
                htmlFor="confirmPassword"
                className="text-sm font-semibold text-[#333333]"
              >
                Confirm password
              </Label>
              <Input
                id="confirmPassword"
                type="password"
                disabled={resetPasswordMutation.isPending}
                placeholder="Confirm your password"
                aria-invalid={!!errors.confirmPassword}
                {...register("confirmPassword")}
                className={cn(
                  "h-12 rounded-lg border-[rgba(204,208,215,0.7)] bg-white px-3 py-[10px] text-base transition-colors focus-visible:ring-0",
                  errors.confirmPassword
                    ? "border-red-500 focus-visible:border-red-500"
                    : "focus-visible:border-[#1FAA73]"
                )}
              />
              {errors.confirmPassword && (
                <p className="text-xs text-red-500">
                  {errors.confirmPassword.message}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={!token || resetPasswordMutation.isPending}
              aria-busy={resetPasswordMutation.isPending}
              className="flex h-12 w-full items-center justify-center gap-2 rounded-lg bg-[#1FAA73] text-base font-semibold text-white shadow-none transition-colors hover:bg-[#1d9f6a] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {resetPasswordMutation.isPending ? (
                <>
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                  <span>Resetting...</span>
                </>
              ) : (
                "Reset Password"
              )}
            </button>
          </form>

          <div
            className="text-center text-[10px] leading-relaxed text-[rgba(8,31,64,0.6)]"
            data-motion-item
          >
            By clicking continue, you agree to our{" "}
            <a
              href="#"
              className="text-[rgba(8,31,64,0.6)] underline hover:opacity-80"
            >
              Terms of Service
            </a>{" "}
            and{" "}
            <a
              href="#"
              className="text-[rgba(8,31,64,0.6)] underline hover:opacity-80"
            >
              Privacy Policy
            </a>
            .
          </div>
        </div>
      </main>
    </div>
  );
}
