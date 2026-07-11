import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Setup Password",
};

export default function SetupPasswordLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
