import { NavBar } from "@/components/layout/nav-bar";

export default function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="flex h-screen flex-col overflow-hidden">
      <NavBar />
      <main className="min-h-0 flex-1 overflow-y-auto" data-lenis-prevent>
        {children}
      </main>
    </div>
  );
}
