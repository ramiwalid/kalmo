"use client";

import { X } from "lucide-react";
import { Dialog } from "radix-ui";
import type { ReactNode } from "react";
import { Drawer } from "vaul";
import { useIsDesktop } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { Button } from "./button";

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  /** Shown at the right of the title row, like a meal picker. */
  action?: ReactNode;
  /**
   * Takes all the height there is and leaves scrolling to the children, for content with its own
   * pinned parts (a search field over results, a chat over its input).
   */
  full?: boolean;
  children: ReactNode;
};

/**
 * A bottom drawer on phones, a centred dialog on larger screens. On phones it rides on top of the
 * keyboard and never grows past the visible screen (see lib/viewport.ts).
 */
export function Sheet({ open, onOpenChange, title, description, action, full, children }: Props) {
  const desktop = useIsDesktop();
  const overlay = "fixed inset-0 z-40 bg-black/60 backdrop-blur-[2px]";
  const described = description ? {} : { "aria-describedby": undefined };

  if (desktop) {
    return (
      <Dialog.Root open={open} onOpenChange={onOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className={overlay} />
          <Dialog.Content
            {...described}
            className={cn(
              "fixed top-1/2 left-1/2 z-50 flex max-h-[85dvh] w-[min(92vw,30rem)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-3xl border bg-card p-6 shadow-2xl shadow-black/50",
              full && "h-[min(85dvh,46rem)] w-[min(92vw,34rem)]",
            )}
          >
            <div className="mb-4 flex shrink-0 items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <Dialog.Title className="text-lg font-semibold text-balance">{title}</Dialog.Title>
                {description && (
                  <Dialog.Description className="mt-1 text-sm text-muted-foreground">
                    {description}
                  </Dialog.Description>
                )}
              </div>
              {action}
              <Dialog.Close asChild>
                <Button variant="ghost" size="icon" aria-label="Close" className="-mt-1.5 -mr-2">
                  <X />
                </Button>
              </Dialog.Close>
            </div>
            <div className={cn("flex min-h-0 flex-1 flex-col", !full && "-mx-1 overflow-y-auto px-1")}>
              {children}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    );
  }
  return (
    <Drawer.Root open={open} onOpenChange={onOpenChange} repositionInputs={false}>
      <Drawer.Portal>
        <Drawer.Overlay className={overlay} />
        <Drawer.Content
          {...described}
          className={cn(
            "sheet-drawer fixed inset-x-0 z-50 flex flex-col rounded-t-3xl border-t bg-card shadow-2xl shadow-black outline-none",
            full && "sheet-drawer-full",
          )}
        >
          <div aria-hidden className="mx-auto mt-2.5 h-1 w-10 shrink-0 rounded-full bg-zinc-600" />
          <div className="flex min-h-11 shrink-0 items-center gap-3 px-5 pt-2">
            <div className="min-w-0 flex-1">
              <Drawer.Title className="text-lg font-semibold text-balance">{title}</Drawer.Title>
              {description && (
                <Drawer.Description className="mt-0.5 text-sm text-muted-foreground">
                  {description}
                </Drawer.Description>
              )}
            </div>
            {action}
          </div>
          <div
            className={cn(
              "sheet-pad flex min-h-0 flex-1 flex-col px-5 pt-4",
              !full && "overflow-y-auto overscroll-contain",
            )}
          >
            {children}
          </div>
        </Drawer.Content>
      </Drawer.Portal>
    </Drawer.Root>
  );
}
