"use client";

import * as React from "react";
import * as CheckboxPrimitive from "@radix-ui/react-checkbox";

import { cn } from "@/lib/utils";

// Drop-in Radix-Checkbox replacement with a stroke-drawn tick animation.
// - Tick path uses pathLength=1 + stroke-dasharray/offset to draw itself in.
// - Container has a bouncy spring on scale + soft green glow when checked.
// - All transitions are wrapped in motion-safe so users with reduced motion
//   get an instant snap.
const AnimatedCheckbox = React.forwardRef<
  React.ElementRef<typeof CheckboxPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof CheckboxPrimitive.Root>
>(({ className, ...props }, ref) => (
  <CheckboxPrimitive.Root
    ref={ref}
    className={cn(
      "group relative h-[18px] w-[18px] shrink-0 rounded-full border-[1.5px] outline-none",
      "border-[rgba(8,31,64,0.22)] bg-white",
      "motion-safe:[transition-property:background-color,border-color,transform,box-shadow]",
      "motion-safe:[transition-duration:200ms]",
      "motion-safe:[transition-timing-function:cubic-bezier(0.34,1.56,0.64,1)]",
      "hover:border-[rgba(31,170,115,0.55)]",
      "focus-visible:ring-2 focus-visible:ring-[rgba(31,170,115,0.30)] focus-visible:ring-offset-1",
      "disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:border-[rgba(8,31,64,0.22)]",
      "data-[state=checked]:border-[#1faa73]",
      "data-[state=checked]:bg-[#1faa73]",
      "data-[state=checked]:scale-[1.06]",
      "data-[state=checked]:shadow-[0_2px_6px_-1px_rgba(31,170,115,0.45)]",
      className,
    )}
    {...props}
  >
    <svg
      viewBox="0 0 18 18"
      fill="none"
      className="pointer-events-none absolute inset-0 h-full w-full"
      aria-hidden="true"
    >
      <path
        d="M4 9.3 L7.5 12.8 L13.8 6.2"
        stroke="white"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={1}
        className={cn(
          "[stroke-dasharray:1] [stroke-dashoffset:1]",
          "motion-safe:[transition-property:stroke-dashoffset]",
          "motion-safe:[transition-duration:260ms]",
          "motion-safe:[transition-timing-function:cubic-bezier(0.65,0,0.35,1)]",
          "group-data-[state=checked]:[stroke-dashoffset:0]",
        )}
      />
    </svg>
  </CheckboxPrimitive.Root>
));
AnimatedCheckbox.displayName = "AnimatedCheckbox";

export { AnimatedCheckbox };
