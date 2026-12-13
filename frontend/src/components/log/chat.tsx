"use client";

import {
  createContext,
  useContext,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import type { DraftItem } from "@/lib/api";
import { foodName, n0 } from "@/lib/format";

export type Turn = {
  id: string;
  role: "user" | "assistant";
  text: string;
  draft?: DraftItem[];
  logged?: boolean;
};

type Chat = { turns: Turn[]; setTurns: Dispatch<SetStateAction<Turn[]>> };
const ChatContext = createContext<Chat | null>(null);

/** One conversation, whichever of the three places (page, sheet, side panel) shows it. */
export function ChatProvider({ children }: { children: ReactNode }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  return <ChatContext value={{ turns, setTurns }}>{children}</ChatContext>;
}
export function useChat(): Chat {
  const chat = useContext(ChatContext);
  if (!chat) throw new Error("useChat needs ChatProvider");
  return chat;
}

/** What the assistant sees of earlier turns, so "make the rice 200 g" has something to refer to. */
export function asHistory(turns: Turn[]) {
  return turns.slice(-10).map(({ role, text, draft, logged }) => {
    const items = draft
      ?.filter((d) => d.food)
      .map((d) => `${foodName(d.food!.description, d.food!.brand)} ${n0(d.grams)} g`)
      .join(", ");
    const note = items ? `\n[${logged ? "Logged" : "Draft, not logged"}: ${items}]` : "";
    return { role, text: (text + note).slice(0, 4000) };
  });
}
