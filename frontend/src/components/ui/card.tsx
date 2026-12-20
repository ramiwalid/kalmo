import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

export const Card = ({ className, ...props }: ComponentProps<"section">) => (
  <section className={cn("rounded-2xl border bg-card p-4 md:p-6", className)} {...props} />
);

export const Skeleton = ({ className }: { className?: string }) => (
  <div aria-hidden className={cn("animate-pulse rounded-2xl bg-card", className)} />
);
