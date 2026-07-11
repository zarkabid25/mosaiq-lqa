"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useZodForm } from "@/hooks/use-zod-form";
import { useSetupPassword } from "@/hooks/use-setup-password";
import { setupPasswordSchema } from "@/utils/schema";
import { SetupPasswordFormProps, SetupPasswordValues } from "@/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/utils/cn";
import { toast } from "sonner";
import { LoaderCircle } from "lucide-react";
import { sectionStaggerIn } from "@/lib/motion/presets";
import { useMotionContext } from "@/components/motion/motion-provider";

export function SetupPasswordForm({ onSuccess }: SetupPasswordFormProps) {
  const searchParams = useSearchParams();
  const token = searchParams.get("token");
  const containerRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useZodForm(setupPasswordSchema);

  const setupPasswordMutation = useSetupPassword({
    onSuccess: () => {
      if (onSuccess) onSuccess();
    },
  });

  const onSubmit = async (data: SetupPasswordValues) => {
    if (!token) {
      toast.error("Invalid invitation link", {
        description: "Please check your invitation email and try again.",
        duration: 4000,
      });
      return;
    }

    await setupPasswordMutation.mutateAsync({
      token,
      password: data.password,
      password_confirm: data.confirmPassword,
    });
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
          Setup your password
        </h1>
        <p className="text-sm font-normal text-[#666666]">
          You have been invited to assess translations.
        </p>
      </div>

      {!token && (
        <div
          className="rounded-lg bg-amber-50 p-4 text-sm text-amber-600"
          data-motion-item
        >
          Invalid or missing invitation token. Please check your invitation
          email and try again.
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

        <Button
          type="submit"
          disabled={!token || setupPasswordMutation.isPending}
          aria-busy={setupPasswordMutation.isPending}
          className="h-12 w-full rounded-lg bg-[#1FAA73] text-base font-semibold text-white shadow-none hover:bg-[#1d9f6a] disabled:cursor-not-allowed disabled:opacity-50"
        >
          {setupPasswordMutation.isPending ? (
            <>
              <LoaderCircle className="h-4 w-4 animate-spin" />
              <span>Setting up...</span>
            </>
          ) : (
            "Create Account"
          )}
        </Button>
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
  );
}
