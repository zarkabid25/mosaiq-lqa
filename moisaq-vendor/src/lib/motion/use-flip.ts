"use client";

import { RefObject, useLayoutEffect, useRef } from "react";
import { gsap } from "gsap/gsap-core";
import { Flip } from "gsap/Flip";

import { motionDurations, motionEasings } from "./tokens";

type UseFlipOptions = {
  selector?: string;
  disabled?: boolean;
};

function toGsapEase(easing: string): string {
  if (easing === motionEasings.springSoft) return "back.out(1.2)";
  if (easing === motionEasings.springSnappy) return "back.out(1.6)";
  if (easing === motionEasings.springExpressive) return "elastic.out(1, 0.72)";
  if (easing === motionEasings.smoothOut) return "power3.out";
  return easing;
}

export function useFlipAnimation(
  containerRef: RefObject<HTMLElement | null>,
  deps: ReadonlyArray<unknown>,
  options: UseFlipOptions = {}
) {
  const previousStateRef = useRef<Flip.FlipState | null>(null);
  const selector = options.selector ?? "[data-flip-key]";
  const disabled = options.disabled ?? false;
  const depsKey = JSON.stringify(deps);

  useLayoutEffect(() => {
    const container = containerRef.current;
    if (!container || disabled) {
      previousStateRef.current = null;
      return;
    }

    const elements = Array.from(
      container.querySelectorAll<HTMLElement>(selector)
    );
    if (!elements.length) {
      previousStateRef.current = null;
      return;
    }

    const previousState = previousStateRef.current;
    if (previousState) {
      Flip.from(previousState, {
        targets: elements,
        duration: motionDurations.base / 1000,
        ease: toGsapEase(motionEasings.springSoft),
        absolute: false,
        nested: true,
        prune: true,
        onEnter: (els) => {
          gsap.fromTo(
            els,
            { autoAlpha: 0, y: 8 },
            {
              autoAlpha: 1,
              y: 0,
              duration: motionDurations.fast / 1000,
              ease: toGsapEase(motionEasings.springSoft),
            }
          );
        },
      });
    }

    previousStateRef.current = Flip.getState(elements);
  }, [containerRef, selector, disabled, depsKey]);
}
