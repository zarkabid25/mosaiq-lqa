"use client";

import { Fragment, type ComponentType } from "react";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";

interface StepNavigationProps {
  currentStep: number;
  steps: Array<{
    title: string;
    subtitle: string;
    icon: ComponentType<any>;
    iconClassName?: string;
  }>;
  maxAvailableStep?: number;
  onStepClick?: (stepIndex: number) => void;
}

export function StepNavigation({
  currentStep,
  steps,
  maxAvailableStep,
  onStepClick,
}: StepNavigationProps) {
  const safeCurrentStep = Math.max(0, Math.min(currentStep, steps.length - 1));
  const safeMaxAvailableStep = Math.max(
    safeCurrentStep,
    maxAvailableStep ?? safeCurrentStep
  );

  if (!steps.length) {
    return null;
  }

  return (
    <div className="w-full overflow-x-hidden">
      <div className="w-full px-5 pb-2 pt-1">
        <div className="flex items-start">
          {steps.map((step, index) => {
            const Icon = step.icon;
            const isCompleted = index < safeCurrentStep;
            const isActive = index === safeCurrentStep;
            const isEnabled = index <= safeMaxAvailableStep;
            const hasLeftConnector = index > 0;
            const hasRightConnector = index < steps.length - 1;
            const isLeftConnectorCompleted = index <= safeCurrentStep;
            const isRightConnectorCompleted = index < safeCurrentStep;

            return (
              <Fragment key={step.title}>
                <div
                  className={cn(
                    "relative z-10 flex min-w-0 items-start",
                    hasRightConnector ? "flex-1" : "flex-initial"
                  )}
                >
                  {hasLeftConnector && (
                    <span
                      className={cn(
                        "absolute left-0 right-[86px] top-[22px] block h-px transition-colors",
                        isLeftConnectorCompleted
                          ? "bg-[#1faa73]"
                          : "bg-[#e8ecef]"
                      )}
                    />
                  )}

                  {hasRightConnector && (
                    <span
                      className={cn(
                        "absolute left-[86px] right-0 top-[22px] block h-px transition-colors",
                        isRightConnectorCompleted
                          ? "bg-[#1faa73]"
                          : "bg-[#e8ecef]"
                      )}
                    />
                  )}

                  <div className="relative flex w-32 shrink-0 flex-col items-center gap-3 text-center">
                    <button
                      type="button"
                      onClick={() => isEnabled && onStepClick?.(index)}
                      disabled={!isEnabled}
                      className={cn(
                        "relative z-10 flex h-11 w-11 items-center justify-center rounded-full border-[1.5px] transition-colors",
                        isCompleted &&
                          "cursor-pointer border-[#1faa73] bg-[#1faa73] text-white",
                        isActive && "cursor-pointer border-[#081f40] bg-[#081f40] text-white",
                        !isCompleted &&
                          !isActive &&
                          "border-[#e6ebf2] bg-white text-[#b8c0cc] shadow-[0_0_0_4px_#fff]",
                        !isEnabled && "cursor-not-allowed"
                      )}
                    >
                      {isCompleted ? (
                        <Check className="h-[18px] w-[18px]" strokeWidth={2.1} />
                      ) : (
                        <Icon
                          className={cn("h-[18px] w-[18px]", step.iconClassName)}
                          strokeWidth={1.9}
                        />
                      )}
                    </button>

                    <span
                      className={cn(
                        "w-[190px] text-center text-[13px] leading-[normal]",
                        (isCompleted || isActive)
                          ? "text-[#081f40]"
                          : "text-[rgba(8,31,64,0.6)]",
                        isActive ? "font-semibold" : "font-medium"
                      )}
                    >
                      {step.title}
                    </span>
                  </div>
                </div>
              </Fragment>
            );
          })}
        </div>
      </div>
    </div>
  );
}
