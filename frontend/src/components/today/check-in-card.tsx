"use client";

import { toast } from "sonner";
import { api } from "@/lib/api";
import { n0, signed } from "@/lib/format";
import { useAction, useCheckIn } from "@/lib/hooks";
import { Button } from "../ui/button";
import { Card } from "../ui/card";

export function CheckInCard() {
  const { data: c } = useCheckIn();
  const decide = useAction(
    (accept: boolean) => api.post("/checkin", { accept }),
    ["checkin", "day", "trends"],
  );
  if (!c?.due || !c.ready) return null;
  const hold = c.delta_kcal === 0;
  return (
    <Card className="flex flex-wrap items-center gap-x-8 gap-y-3 border-primary/30 bg-primary/8">
      <div className="min-w-0 flex-1 basis-80">
        <h2 className="font-medium md:text-lg">
          {hold ? "Weekly check-in: keep your target" : `Weekly check-in: ${signed(c.delta_kcal)} kcal a day`}
        </h2>
        <p className="mt-1 text-sm text-pretty text-muted-foreground md:text-base">
          You&apos;re burning about {n0(c.tdee_kcal)} kcal a day.{" "}
          {c.reason === "at_floor"
            ? `${n0(c.new_target.kcal)} kcal is the lowest this app will go, so your goal may take a little longer.`
            : hold
              ? `${n0(c.current_kcal)} kcal still fits your goal.`
              : `Moving from ${n0(c.current_kcal)} to ${n0(c.new_target.kcal)} kcal keeps you on pace: ${n0(c.new_target.protein_g)} g protein, ${n0(c.new_target.carb_g)} g carbs, ${n0(c.new_target.fat_g)} g fat.`}
        </p>
      </div>
      <div className="flex gap-2">
        <Button
          disabled={decide.isPending}
          onClick={() =>
            decide.mutate(true, {
              onSuccess: () =>
                toast.success(hold ? "Target kept" : `New target: ${n0(c.new_target.kcal)} kcal`),
            })
          }
        >
          {hold ? "Got it" : `Use ${n0(c.new_target.kcal)} kcal`}
        </Button>
        {!hold && (
          <Button variant="ghost" disabled={decide.isPending} onClick={() => decide.mutate(false)}>
            Keep {n0(c.current_kcal)}
          </Button>
        )}
      </div>
    </Card>
  );
}
