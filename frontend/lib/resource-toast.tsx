import { CircleCheckBig } from "lucide-react";

export const resourceSuccessToastOptions = {
  closeButton: true,
  duration: 4000,
  icon: <CircleCheckBig className="h-4 w-4 text-[#1EE05A]" strokeWidth={2.2} />,
  style: {
    background: "#111827",
    color: "#FFFFFF",
    border: "1px solid rgba(17, 24, 39, 0.96)",
    borderRadius: "12px",
    boxShadow: "0 18px 40px rgba(0, 0, 0, 0.22)",
    padding: "14px 18px 14px 16px",
  },
} as const;
