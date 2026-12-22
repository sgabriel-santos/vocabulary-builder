import type { ReactNode } from "react";

import { Skeleton } from "@/components/ui/skeleton";

function Loading({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div role="status" className={className}>
      <span className="sr-only">Carregando…</span>
      {children}
    </div>
  );
}

export function ListSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <Loading className="bg-card divide-y border-y">
      {Array.from({ length: rows }, (_, index) => (
        <div key={index} aria-hidden="true" className="flex items-center gap-3 p-4">
          <div className="flex flex-1 flex-col gap-2">
            <Skeleton className="h-4 w-2/5" />
            <Skeleton className="h-3 w-3/5" />
          </div>
          <Skeleton className="h-3.5 w-8" />
        </div>
      ))}
    </Loading>
  );
}

export function DetailSkeleton() {
  return (
    <Loading className="flex flex-col gap-4">
      <div aria-hidden="true" className="flex flex-col gap-2">
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-4 w-1/3" />
      </div>
      <Skeleton aria-hidden="true" className="h-32 rounded-xl" />
      <Skeleton aria-hidden="true" className="h-24 rounded-xl" />
    </Loading>
  );
}

export function CardSkeleton() {
  return (
    <Loading className="bg-card flex flex-col items-center gap-3 rounded-xl border p-6">
      <Skeleton aria-hidden="true" className="h-8 w-1/2" />
      <Skeleton aria-hidden="true" className="h-4 w-3/4" />
      <Skeleton aria-hidden="true" className="h-11 w-full" />
    </Loading>
  );
}
