"use client";

import {
  Calculator,
  ChartLine,
  CloudOff,
  House,
  MessageSquareText,
  PanelLeft,
  Plus,
  RefreshCw,
  Settings,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { useMe, useOnline, usePendingCount } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { ChatProvider } from "./log/chat";
import { LoggerProvider, useLogger } from "./log/logger";
import { Logo } from "./logo";
import { Button } from "./ui/button";

const TODAY = { href: "/", label: "Today", icon: House };
const TRENDS = { href: "/trends", label: "Trends", icon: ChartLine };
const SOLVER = { href: "/solver", label: "Solver", icon: Calculator };
const SETTINGS = { href: "/settings", label: "Settings", icon: Settings };
const ASSISTANT = { href: "/log", label: "Assistant", icon: MessageSquareText };

/** Phones: two tabs either side of the log button. */
const BAR = [TODAY, TRENDS, null, SOLVER, SETTINGS];
const SIDEBAR = [TODAY, ASSISTANT, TRENDS, SOLVER, SETTINGS];

export function AppShell({ children }: { children: ReactNode }) {
  const me = useMe();
  const router = useRouter();
  const signedOut = me.error instanceof ApiError && me.error.status === 401;
  const needsProfile = me.data !== undefined && me.data.profile === null;

  useEffect(() => {
    if (signedOut) router.replace("/login");
    else if (needsProfile) router.replace("/setup");
  }, [signedOut, needsProfile, router]);

  if (signedOut || !me.data?.profile) {
    const stuck = me.isError && !signedOut;
    return (
      <div className="grid min-h-dvh place-content-center justify-items-center gap-4 p-6 text-center">
        <Logo className="size-12" />
        {stuck && (
          <>
            <p className="max-w-xs text-muted-foreground">Can&apos;t reach the server right now.</p>
            <Button variant="secondary" onClick={() => me.refetch()}>
              Try again
            </Button>
          </>
        )}
      </div>
    );
  }
  return (
    <ChatProvider>
      <LoggerProvider>
        <Frame>{children}</Frame>
      </LoggerProvider>
    </ChatProvider>
  );
}

function Frame({ children }: { children: ReactNode }) {
  const path = usePathname();
  const log = useLogger();
  const [wide, setWide] = useState(true);

  return (
    <div className="md:flex">
      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 flex-col border-r bg-background/60 px-3 py-4 md:flex",
          wide ? "w-60" : "w-18",
        )}
      >
        <div className={cn("mb-5 flex items-center gap-2", wide ? "justify-between pl-2" : "justify-center")}>
          {wide && (
            <span className="flex items-center gap-2.5 text-lg font-semibold">
              <Logo className="size-7" /> Kalmo
            </span>
          )}
          <Button
            variant="ghost"
            size="icon"
            aria-label={wide ? "Collapse sidebar" : "Expand sidebar"}
            aria-expanded={wide}
            onClick={() => setWide(!wide)}
          >
            <PanelLeft />
          </Button>
        </div>
        <Button
          size="lg"
          aria-label="Log food or weight"
          title={wide ? undefined : "Log"}
          onClick={() => log()}
          className={cn("mb-5", !wide && "px-0")}
        >
          <Plus className="!size-5" />
          {wide && "Log"}
        </Button>
        <nav aria-label="Main" className="flex flex-1 flex-col gap-1">
          {SIDEBAR.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              aria-label={label}
              title={wide ? undefined : label}
              className={cn(
                "flex h-12 items-center gap-3 rounded-xl px-3 text-base transition-colors last:mt-auto",
                !wide && "justify-center",
                path === href
                  ? "bg-raised text-foreground"
                  : "text-muted-foreground hover:bg-raised/60 hover:text-foreground",
              )}
            >
              <Icon className={cn("size-5 shrink-0", path === href && "text-primary")} />
              {wide && label}
            </Link>
          ))}
        </nav>
      </aside>

      <div
        className={cn(
          "min-w-0 flex-1 pt-[env(safe-area-inset-top)]",
          path !== "/log" && "pb-[calc(var(--nav-height)+var(--safe-bottom)+2rem)] md:pb-10",
        )}
      >
        <SyncStatus />
        {children}
      </div>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 border-t border-white/5 bg-background/80 pb-[var(--safe-bottom)] backdrop-blur-xl backdrop-saturate-150 md:hidden"
      >
        <div className="mx-auto grid h-[var(--nav-height)] max-w-lg grid-cols-5">
          {BAR.map((tab) =>
            tab ? (
              <Link
                key={tab.href}
                href={tab.href}
                aria-current={path === tab.href ? "page" : undefined}
                className={cn(
                  "flex flex-col items-center justify-center gap-1 text-[0.6875rem] font-medium transition-colors",
                  path === tab.href ? "text-foreground" : "text-muted-foreground",
                )}
              >
                <tab.icon className={cn("size-[1.375rem]", path === tab.href && "text-primary")} />
                {tab.label}
              </Link>
            ) : (
              <div key="log" className="grid place-items-center">
                <button
                  type="button"
                  aria-label="Log food or weight"
                  onClick={() => log()}
                  className="-mt-5 grid size-14 place-items-center rounded-full bg-gradient-to-br from-primary-strong to-violet-500 text-white shadow-lg ring-4 shadow-primary-strong/40 ring-background transition-transform active:scale-95"
                >
                  <Plus className="size-7" strokeWidth={2.4} />
                </button>
              </div>
            ),
          )}
        </div>
      </nav>
    </div>
  );
}

function SyncStatus() {
  const online = useOnline();
  const pending = usePendingCount();
  const [slow, setSlow] = useState(false);
  const waiting = pending > 0;
  useEffect(() => {
    const t = setTimeout(() => setSlow(waiting), waiting ? 3000 : 0);
    return () => clearTimeout(t);
  }, [waiting]);

  if (online && !(slow && waiting)) return null;
  const Icon = online ? RefreshCw : CloudOff;
  const changes = `${pending} ${pending === 1 ? "change" : "changes"}`;
  return (
    <p
      role="status"
      className="flex items-center justify-center gap-2 border-b border-over/20 bg-over/8 px-4 py-2 text-sm text-over"
    >
      <Icon className="size-4 shrink-0" />
      {online
        ? `Reconnecting. ${changes} saved on this device.`
        : waiting
          ? `Offline. ${changes} saved here and will sync.`
          : "Offline. You can keep logging."}
    </p>
  );
}

/** Page heading row, the same on every screen. */
export function PageHeader({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <header className="flex min-h-16 items-center justify-between gap-3 md:min-h-20">
      <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
      {children}
    </header>
  );
}
