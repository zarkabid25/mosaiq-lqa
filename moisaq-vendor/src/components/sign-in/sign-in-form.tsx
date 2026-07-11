"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useZodForm } from "@/hooks/use-zod-form";
import { signInSchema } from "@/utils/schema";
import { SignInValues } from "@/types";
import { login } from "@/services";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/utils/cn";
import Link from "next/link";
import { toast } from "sonner";
import type { AxiosError } from "axios";
import { LoaderCircle } from "lucide-react";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";
import { UnsupportedLoginRoleError } from "@/services/auth-service";

export function SignInForm() {
  const router = useRouter();
  const [isLoading, setIsLoading] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useZodForm(signInSchema, {
    defaultValues: {
      email: "",
      password: "",
    },
  });

  const onSubmit = async (data: SignInValues) => {
    setIsLoading(true);
    try {
      await login(data);
      toast.success("Signed in successfully", {
        duration: 2000,
      });
      router.push("/vendor/dashboard");
    } catch (err) {
      if (err instanceof UnsupportedLoginRoleError) {
        toast.error("Sign in failed", {
          description: err.message,
          duration: 4000,
        });
        return;
      }

      const axiosError = err as AxiosError<{
        message?: string;
        error?: string;
      }>;
      const message =
        axiosError.response?.data?.message ??
        axiosError.response?.data?.error ??
        (err instanceof Error ? err.message : undefined) ??
        "Sign in failed. Please check your email and password.";
      toast.error("Sign in failed", {
        description: message,
        duration: 4000,
      });
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    sectionStaggerIn(containerRef.current, reducedMotion);
  }, [reducedMotion]);

  return (
    <div
      ref={containerRef}
      className="motion-fade-in w-full max-w-[440px] space-y-6 bg-white p-6"
    >
      <div className="space-y-2 text-left" data-motion-item>
        <h1 className="text-2xl font-bold tracking-tight text-[#333333]">
          Sign In to MosAIQ LQA
        </h1>
        <p className="text-sm font-normal text-[#666666]">
          Your platform for Language Quality Assurance.
        </p>
      </div>

      <div className="space-y-6" data-motion-item>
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

          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <Label
                htmlFor="password"
                className="text-sm font-semibold text-[#333333]"
              >
                Password
              </Label>
              <Link
                href="/vendor/forgot-password"
                className="text-xs font-medium text-[#1FAA73] hover:underline"
              >
                Forget password
              </Link>
            </div>
            <Input
              id="password"
              type="password"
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
              <p className="text-xs text-red-500">{errors.password.message}</p>
            )}
          </div>

          <Button
            type="submit"
            disabled={isLoading}
            aria-busy={isLoading}
            className="h-12 w-full rounded-lg bg-[#1FAA73] text-base font-semibold text-white shadow-none hover:bg-[#1d9f6a] disabled:opacity-70"
          >
            {isLoading ? (
              <>
                <LoaderCircle className="h-4 w-4 animate-spin" />
                <span>Signing in…</span>
              </>
            ) : (
              "Sign In"
            )}
          </Button>
        </form>
      </div>
    </div>
  );
}
