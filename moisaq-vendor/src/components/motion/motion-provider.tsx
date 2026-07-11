"use client";

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { gsap } from "gsap/gsap-core";
import { useGSAP } from "@gsap/react";
import { Flip } from "gsap/Flip";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";

export type MotionContextValue = {
  reducedMotion: boolean;
  isTextInputActive: boolean;
};

const MotionContext = createContext<MotionContextValue>({
  reducedMotion: false,
  isTextInputActive: false,
});

let pluginsRegistered = false;

function registerGsapPlugins() {
  if (pluginsRegistered) return;
  gsap.registerPlugin(useGSAP, Flip, ScrollTrigger);
  pluginsRegistered = true;
}

function isTypingElement(target: EventTarget | null): target is HTMLElement {
  if (!(target instanceof HTMLElement)) return false;
  const tagName = target.tagName;
  return (
    tagName === "INPUT" || tagName === "TEXTAREA" || target.isContentEditable
  );
}

export function MotionProvider({ children }: { children: React.ReactNode }) {
  const [reducedMotion, setReducedMotion] = useState(false);
  const [isTextInputActive, setIsTextInputActive] = useState(false);

  registerGsapPlugins();

  useEffect(() => {
    const mediaQuery = window.matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setReducedMotion(mediaQuery.matches);
    sync();
    mediaQuery.addEventListener("change", sync);
    return () => mediaQuery.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    const onFocusIn = (event: FocusEvent) => {
      if (isTypingElement(event.target)) {
        setIsTextInputActive(true);
      }
    };

    const onFocusOut = () => {
      const activeElement = document.activeElement;
      if (!isTypingElement(activeElement)) {
        setIsTextInputActive(false);
      }
    };

    document.addEventListener("focusin", onFocusIn);
    document.addEventListener("focusout", onFocusOut);
    return () => {
      document.removeEventListener("focusin", onFocusIn);
      document.removeEventListener("focusout", onFocusOut);
    };
  }, []);

  useEffect(() => {
    if (reducedMotion) {
      return;
    }

    const lenis = new Lenis({
      duration: 1.05,
      wheelMultiplier: 0.92,
      touchMultiplier: 1.1,
      lerp: 0.11,
      smoothWheel: true,
      syncTouch: false,
      prevent: (node) => {
        if (!(node instanceof HTMLElement)) return false;
        return Boolean(
          node.closest(
            "[data-lenis-prevent], [data-lenis-prevent-wheel], [data-lenis-prevent-touch]"
          )
        );
      },
    });

    const onTick = (time: number) => {
      lenis.raf(time * 1000);
    };

    gsap.ticker.add(onTick);
    lenis.on("scroll", ScrollTrigger.update);

    return () => {
      lenis.off("scroll", ScrollTrigger.update);
      gsap.ticker.remove(onTick);
      lenis.destroy();
    };
  }, [reducedMotion]);

  const value = useMemo(
    () => ({
      reducedMotion,
      isTextInputActive,
    }),
    [reducedMotion, isTextInputActive]
  );

  return (
    <MotionContext.Provider value={value}>{children}</MotionContext.Provider>
  );
}

export function useMotionContext() {
  return useContext(MotionContext);
}
