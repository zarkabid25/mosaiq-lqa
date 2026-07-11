"use client";

import React from "react";
import { Card } from "@/components/ui/card";

type StaticNoticeProps = {
  className?: string;
  children: React.ReactNode;
};

export default function StaticNotice({
  className = "",
  children,
}: StaticNoticeProps) {
  return (
    <div className={className}>
      <Card className="bg-white rounded-[14px] p-4 shadow-sm">
        <div className="rounded-[10px] border-2 border-dashed border-gray-300 p-6 text-center text-gray-600">
          {children}
        </div>
      </Card>
    </div>
  );
}

