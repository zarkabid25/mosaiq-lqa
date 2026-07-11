import { Button } from "@/components/ui/button";
import { CheckCircle2 } from "lucide-react";
import { WorkspaceReadyProps } from "@/types";

export function WorkspaceReady({ onContinue }: WorkspaceReadyProps) {
  return (
    <div className="motion-fade-in flex w-full max-w-[440px] flex-col items-center justify-center space-y-6 bg-white p-6 text-center">
      <div className="flex items-center justify-center" data-motion-item>
        <div className="rounded-full bg-white p-2">
          <CheckCircle2
            className="h-16 w-16 fill-[#1FAA73] text-[#1FAA73]"
            strokeWidth={1}
          />
        </div>
      </div>

      <div className="space-y-2" data-motion-item>
        <h1 className="text-2xl font-bold tracking-tight text-[#333333]">
          Your workspace is ready
        </h1>
        <p className="text-sm font-normal text-[#666666]">
          You can now access tasks assigned to you.
        </p>
      </div>

      <Button
        onClick={onContinue}
        className="h-12 w-full rounded-lg bg-[#1FAA73] text-base font-semibold text-white shadow-none hover:bg-[#1d9f6a]"
        data-motion-item
      >
        Continue
      </Button>
    </div>
  );
}
