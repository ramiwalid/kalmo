import type { ReactNode } from "react";
import { Logo } from "../logo";
import { TrendArt } from "./trend-art";

/** The signed-out pages: a form, with the picture beside it on wide screens and above it on phones. */
export function AuthLayout({
  title,
  intro,
  children,
  footer,
}: {
  title: string;
  intro?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="grid min-h-dvh grid-rows-[auto_1fr] lg:grid-cols-[minmax(26rem,1fr)_1.25fr] lg:grid-rows-1">
      <div className="relative h-[clamp(4.5rem,60dvh-19rem,13rem)] overflow-hidden lg:order-2 lg:h-auto lg:border-l lg:bg-card">
        <TrendArt className="absolute inset-0 size-full" />
        <div className="absolute inset-x-0 bottom-0 h-1/2 bg-linear-to-t from-background lg:from-card lg:via-card/80" />
        <div className="absolute inset-x-0 bottom-0 hidden p-10 lg:block xl:p-14">
          <p className="max-w-[18ch] text-2xl leading-tight font-semibold tracking-tight text-balance">
            See the trend behind the daily noise.
          </p>
          <p className="mt-3 max-w-[46ch] text-muted-foreground">
            Kalmo works out what you really burn from what you eat and weigh, then sets your targets to match.
          </p>
        </div>
      </div>
      <main className="flex flex-col px-5 pb-[calc(1.5rem+var(--safe-bottom))] sm:px-8 lg:min-h-dvh lg:py-8">
        <p className="hidden items-center gap-2 font-semibold lg:flex">
          <Logo className="size-6" /> Kalmo
        </p>
        <div className="mx-auto w-full max-w-80 pt-5 lg:my-auto lg:max-w-74 lg:py-8">
          <p className="mb-5 flex items-center gap-2 font-semibold lg:hidden">
            <Logo className="size-6" /> Kalmo
          </p>
          <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
          {intro && <p className="mt-1.5 text-sm text-pretty text-muted-foreground">{intro}</p>}
          {/* Shorter controls than the rest of the app, but only where there is a mouse. */}
          <div className="mt-6 lg:[&_button:not([aria-label])]:h-10 lg:[&_input]:h-10">{children}</div>
          {footer && <p className="mt-5 text-center text-sm text-muted-foreground">{footer}</p>}
        </div>
      </main>
    </div>
  );
}
