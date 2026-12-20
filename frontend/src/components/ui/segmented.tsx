import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export function Segmented<T extends string | number>({
  label,
  options,
  value,
  onChange,
  className,
}: {
  label: string;
  options: { value: T; label: string; icon?: LucideIcon }[];
  value: T;
  onChange: (v: T) => void;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className={cn("flex rounded-xl border bg-background p-1", className)}
    >
      {options.map(({ value: v, label: text, icon: Icon }) => (
        <button
          key={v}
          type="button"
          aria-pressed={v === value}
          onClick={() => onChange(v)}
          className={cn(
            "min-h-11 min-w-0 flex-1 rounded-lg px-2 text-sm font-medium transition-colors md:min-h-9",
            Icon && "flex flex-col items-center justify-center gap-0.5 py-1.5 text-xs md:min-h-12",
            v === value
              ? "bg-raised text-foreground shadow-sm ring-1 ring-white/5"
              : "text-muted-foreground hover:text-foreground",
          )}
        >
          {Icon && <Icon className={cn("size-5", v === value && "text-primary")} />}
          <span className="truncate">{text}</span>
        </button>
      ))}
    </div>
  );
}
