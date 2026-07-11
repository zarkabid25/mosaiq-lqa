export const motionDurations = {
  micro: 140,
  fast: 220,
  base: 360,
  slow: 560,
} as const;

export const motionEasings = {
  springSoft: "cubic-bezier(0.34, 1.56, 0.64, 1)",
  springSnappy: "cubic-bezier(0.3, 1.4, 0.4, 1)",
  springExpressive: "cubic-bezier(0.22, 1.24, 0.36, 1)",
  smoothOut: "cubic-bezier(0.22, 1, 0.36, 1)",
} as const;

export const motionStagger = {
  desktop: 40,
  mobile: 30,
} as const;

export type MotionPresetName =
  | "pageEnter"
  | "sectionStaggerIn"
  | "panelSlideLeft"
  | "panelSlideRight"
  | "accordionOpen"
  | "accordionClose"
  | "pressFeedback";

export type MotionTimingKey = keyof typeof motionDurations;
export type MotionEasingKey = keyof typeof motionEasings;
