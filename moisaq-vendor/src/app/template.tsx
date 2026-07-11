"use client";

import { useRef } from "react";
import { useGSAP } from "@gsap/react";

import { useMotionContext } from "@/components/motion/motion-provider";
import { pageEnter } from "@/lib/motion/presets";

export default function Template({ children }: { children: React.ReactNode }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { reducedMotion } = useMotionContext();

  useGSAP(
    () => {
      pageEnter(containerRef.current, reducedMotion);
    },
    { scope: containerRef, dependencies: [reducedMotion] }
  );

  return <div ref={containerRef}>{children}</div>;
}
