"use client";

import {
  CloudOff,
  LineChart,
  PanelLeft,
  Plus,
  RefreshCw,
  Scale,
  Settings,
  Sun,
  Utensils,
} from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { ApiError } from "@/lib/api";
import { useMe, useOnline, usePendingCount, useToday } from "@/lib/hooks";
import { cn } from "@/lib/utils";
import { ChatProvider } from "./log/chat";
import { LogPanel } from "./log/log-panel";
import { Logo } from "./logo";
import { Button } from "./ui/button";
import { Sheet } from "./ui/sheet";

const TABS = [
  { href: "/", label: "Today", icon: Sun },
  { href: "/log", label: "Log", icon: Utensils },
  { href: "/trends", label: "Trends", icon: LineChart },
  { href: "/solver", label: "Solver", icon: Scale },
];
const SETTINGS = { href: "/settings", label: "Settings", icon: Settings };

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
      <Frame>{children}</Frame>
    </ChatProvider>
  );
}

function Frame({ children }: { children: ReactNode }) {
  const path = usePathname();
  const today = useToday();
  const [wide, setWide] = useState(true);
  const [adding, setAdding] = useState(false);

  return (
    <div className="md:flex">
      <aside
        className={cn(
          "sticky top-0 hidden h-dvh shrink-0 flex-col border-r px-3 py-4 md:flex",
          wide ? "w-56" : "w-18",
        )}
      >
        <div className={cn("mb-6 flex items-center gap-2", wide ? "justify-between pl-2" : "justify-center")}>
          {wide && (
            <span className="flex items-center gap-2.5 text-lg font-semibold">
              <Logo className="size-7" /> Trendline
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
        <nav aria-label="Main" className="flex flex-1 flex-col gap-1">
          {[...TABS, SETTINGS].map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              aria-current={path === href ? "page" : undefined}
              aria-label={label}
              title={wide ? undefined : label}
              className={cn(
                "flex h-12 items-center gap-3 rounded-lg px-3 text-base transition-colors last:mt-auto",
                !wide && "justify-center",
                path === href ? "bg-raised text-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <Icon className="size-5 shrink-0" />
              {wide && label}
            </Link>
          ))}
        </nav>
      </aside>

      <div
        className={cn(
          "min-w-0 flex-1 pt-[env(safe-area-inset-top)]",
          path !== "/log" && "pb-[calc(var(--nav-height)+var(--safe-bottom)+5rem)] md:pb-10",
        )}
      >
        <SyncStatus />
        {children}
      </div>

      {path !== "/log" && path !== "/settings" && (
        <button
          type="button"
          aria-label="Log food"
          onClick={() => setAdding(true)}
          className="fixed right-4 bottom-[calc(var(--nav-height)+var(--safe-bottom)+1rem)] z-30 grid size-14 place-items-center rounded-full bg-primary-strong text-white shadow-lg shadow-black/50 transition-transform active:scale-95 md:bottom-6 xl:hidden"
        >
          <Plus className="size-6" />
        </button>
      )}
      <Sheet open={adding} onOpenChange={setAdding} title="Log food">
        <LogPanel date={today} onLogged={() => setAdding(false)} />
      </Sheet>

      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-20 flex border-t bg-background pb-[var(--safe-bottom)] md:hidden"
      >
        {TABS.map(({ href, label, icon: Icon }) => (
          <Link
            key={href}
            href={href}
            aria-current={path === href ? "page" : undefined}
            className={cn(
              "flex h-[var(--nav-height)] flex-1 flex-col items-center justify-center gap-1 text-xs",
              path === href ? "text-foreground" : "text-muted-foreground",
            )}
          >
            <Icon className={cn("size-5", path === href && "text-primary")} />
            {label}
          </Link>
        ))}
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
      className="flex items-center justify-center gap-2 border-b bg-card px-4 py-2 text-sm text-muted-foreground"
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
      <h1 className="text-xl font-semibold md:text-2xl">{title}</h1>
      {children}
    </header>
  );
}
