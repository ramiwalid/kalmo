import { cva, type VariantProps } from "class-variance-authority";
import { Slot } from "radix-ui";
import type { ComponentProps } from "react";
import { cn } from "@/lib/utils";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-xl font-medium whitespace-nowrap transition-[background-color,color,transform,opacity] active:scale-[0.98] disabled:opacity-45 disabled:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary:
          "bg-gradient-to-br from-primary-strong to-violet-600 text-white shadow-md shadow-primary-strong/25 hover:brightness-110",
        secondary: "bg-raised text-foreground border hover:bg-zinc-700/50",
        soft: "bg-primary/12 text-primary hover:bg-primary/20",
        ghost: "text-muted-foreground hover:text-foreground hover:bg-raised",
      },
      size: {
        md: "h-11 px-4 text-[0.9375rem]",
        lg: "h-12 px-5 text-base",
        icon: "size-11",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

type Props = ComponentProps<"button"> & VariantProps<typeof button> & { asChild?: boolean };

export function Button({ className, variant, size, asChild, type = "button", ...props }: Props) {
  const classes = cn(button({ variant, size }), className);
  if (asChild) return <Slot.Root className={classes} {...props} />;
  return <button type={type} className={classes} {...props} />;
}
