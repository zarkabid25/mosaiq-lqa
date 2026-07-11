import { gsap } from "gsap/gsap-core";

import { motionDurations, motionEasings, motionStagger } from "./tokens";

type AnimationHandle = gsap.core.Tween | gsap.core.Timeline | null;

function toGsapEase(easing: string | undefined): string {
  if (!easing) return "power3.out";
  if (easing === motionEasings.springSoft) return "back.out(1.2)";
  if (easing === motionEasings.springSnappy) return "back.out(1.6)";
  if (easing === motionEasings.springExpressive) return "elastic.out(1, 0.72)";
  if (easing === motionEasings.smoothOut) return "power3.out";
  return easing;
}

function resolveElement(target: Element | null | undefined) {
  return target instanceof HTMLElement ? target : null;
}

export function pageEnter(
  element: Element | null | undefined,
  reducedMotion = false
): AnimationHandle {
  const node = resolveElement(element);
  if (!node) return null;

  gsap.killTweensOf(node);
  if (reducedMotion) {
    gsap.set(node, { autoAlpha: 1, y: 0, filter: "blur(0px)" });
    return null;
  }

  return gsap.fromTo(
    node,
    { autoAlpha: 0, y: 14, filter: "blur(6px)" },
    {
      autoAlpha: 1,
      y: 0,
      filter: "blur(0px)",
      duration: Math.min(0.45, motionDurations.base / 1000),
      ease: toGsapEase(motionEasings.smoothOut),
      overwrite: "auto",
    }
  );
}

export function sectionStaggerIn(
  container: Element | null | undefined,
  reducedMotion = false,
  itemSelector = "[data-motion-item]"
): AnimationHandle {
  const node = resolveElement(container);
  if (!node) return null;

  const items = Array.from(node.querySelectorAll<HTMLElement>(itemSelector));
  if (!items.length) return null;

  gsap.killTweensOf(items);
  if (reducedMotion) {
    gsap.set(items, { autoAlpha: 1, y: 0 });
    return null;
  }

  const stagger = window.matchMedia("(max-width: 768px)").matches
    ? motionStagger.mobile / 1000
    : motionStagger.desktop / 1000;

  return gsap.fromTo(
    items,
    { autoAlpha: 0, y: 18 },
    {
      autoAlpha: 1,
      y: 0,
      duration: motionDurations.base / 1000,
      ease: toGsapEase(motionEasings.springSoft),
      stagger,
      overwrite: "auto",
    }
  );
}

export function panelSlideLeft(
  element: Element | null | undefined,
  open: boolean,
  reducedMotion = false
): AnimationHandle {
  const node = resolveElement(element);
  if (!node) return null;

  gsap.killTweensOf(node);
  if (reducedMotion) {
    gsap.set(node, { autoAlpha: open ? 1 : 0, x: 0 });
    return null;
  }

  return gsap.fromTo(
    node,
    {
      autoAlpha: open ? 0 : 1,
      x: open ? -24 : 0,
    },
    {
      autoAlpha: open ? 1 : 0,
      x: open ? 0 : -24,
      duration: (open ? motionDurations.base : motionDurations.fast) / 1000,
      ease: toGsapEase(
        open ? motionEasings.springSoft : motionEasings.smoothOut
      ),
      overwrite: "auto",
    }
  );
}

export function panelSlideRight(
  element: Element | null | undefined,
  open: boolean,
  reducedMotion = false
): AnimationHandle {
  const node = resolveElement(element);
  if (!node) return null;

  gsap.killTweensOf(node);
  if (reducedMotion) {
    gsap.set(node, { autoAlpha: open ? 1 : 0, x: 0 });
    return null;
  }

  return gsap.fromTo(
    node,
    {
      autoAlpha: open ? 0 : 1,
      x: open ? 24 : 0,
    },
    {
      autoAlpha: open ? 1 : 0,
      x: open ? 0 : 24,
      duration: (open ? motionDurations.base : motionDurations.fast) / 1000,
      ease: toGsapEase(
        open ? motionEasings.springSoft : motionEasings.smoothOut
      ),
      overwrite: "auto",
    }
  );
}

export function accordionOpen(
  element: HTMLElement | null | undefined,
  reducedMotion = false
): AnimationHandle {
  const node = resolveElement(element);
  if (!node) return null;

  gsap.killTweensOf(node);
  if (reducedMotion) {
    gsap.set(node, { height: "auto", autoAlpha: 1 });
    return null;
  }

  return gsap.fromTo(
    node,
    { height: 0, autoAlpha: 0, overflow: "hidden" },
    {
      height: node.scrollHeight,
      autoAlpha: 1,
      duration: motionDurations.base / 1000,
      ease: toGsapEase(motionEasings.springSoft),
      onComplete: () => {
        gsap.set(node, { height: "auto", overflow: "" });
      },
    }
  );
}

export function accordionClose(
  element: HTMLElement | null | undefined,
  reducedMotion = false
): AnimationHandle {
  const node = resolveElement(element);
  if (!node) return null;

  gsap.killTweensOf(node);
  if (reducedMotion) {
    gsap.set(node, { height: 0, autoAlpha: 0 });
    return null;
  }

  return gsap.fromTo(
    node,
    { height: node.scrollHeight, autoAlpha: 1, overflow: "hidden" },
    {
      height: 0,
      autoAlpha: 0,
      duration: motionDurations.fast / 1000,
      ease: toGsapEase(motionEasings.smoothOut),
      onComplete: () => {
        gsap.set(node, { overflow: "" });
      },
    }
  );
}

export function pressFeedback(
  element: HTMLElement | null | undefined,
  reducedMotion = false
): () => void {
  const node = resolveElement(element);
  if (!node || reducedMotion) return () => undefined;

  const onDown = () => {
    gsap.to(node, {
      scale: 0.98,
      duration: motionDurations.micro / 1000,
      ease: toGsapEase(motionEasings.springSnappy),
      overwrite: "auto",
    });
  };

  const onUp = () => {
    gsap.to(node, {
      scale: 1,
      duration: motionDurations.fast / 1000,
      ease: toGsapEase(motionEasings.springSoft),
      overwrite: "auto",
    });
  };

  node.addEventListener("pointerdown", onDown);
  node.addEventListener("pointerup", onUp);
  node.addEventListener("pointerleave", onUp);

  return () => {
    node.removeEventListener("pointerdown", onDown);
    node.removeEventListener("pointerup", onUp);
    node.removeEventListener("pointerleave", onUp);
  };
}
