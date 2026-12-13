import { Assistant } from "./assistant";

/** The chat, docked to the right edge on wide screens. Narrower ones use the + button or Log tab. */
export const ChatDock = ({ date }: { date: string }) => (
  <aside
    aria-label="Assistant"
    className="fixed inset-y-0 right-0 z-10 hidden w-[var(--dock)] flex-col border-l bg-card px-5 pb-5 xl:flex"
  >
    <h2 className="flex min-h-20 items-center text-xl font-semibold">Log by describing it</h2>
    <Assistant date={date} />
  </aside>
);
