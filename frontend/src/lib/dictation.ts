"use client";

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";

// The Web Speech API isn't in TypeScript's DOM types yet.
type Result = { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> };
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  start(): void;
  stop(): void;
  abort(): void;
  onresult: ((e: Result) => void) | null;
  onend: (() => void) | null;
  onerror: ((e: { error: string }) => void) | null;
};
type Maker = new () => Recognition;

const maker = (): Maker | undefined => {
  const w = window as unknown as { SpeechRecognition?: Maker; webkitSpeechRecognition?: Maker };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition;
};
const nothing = () => () => {};

/** Voice to text. Where it isn't supported, the phone keyboard's own mic key does the same job. */
export function useDictation(onText: (text: string, final: boolean) => void) {
  const supported = useSyncExternalStore(
    nothing,
    () => Boolean(maker()),
    () => false,
  );
  const [listening, setListening] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const active = useRef<Recognition | null>(null);
  const handler = useRef(onText);
  useEffect(() => {
    handler.current = onText;
  });
  useEffect(() => () => active.current?.abort(), []);

  const start = useCallback(() => {
    const Make = maker();
    if (!Make || active.current) return;
    const r = new Make();
    r.lang = navigator.language || "en-US";
    r.interimResults = true;
    r.continuous = false;
    r.onresult = (e) => {
      const parts = Array.from(e.results);
      handler.current(
        parts
          .map((p) => p[0].transcript)
          .join(" ")
          .trim(),
        parts.every((p) => p.isFinal),
      );
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed") setError("Microphone access is off for this site.");
      else if (e.error !== "aborted" && e.error !== "no-speech") setError("Dictation stopped. Try again.");
    };
    r.onend = () => {
      active.current = null;
      setListening(false);
    };
    active.current = r;
    setError(null);
    setListening(true);
    r.start();
  }, []);
  const stop = useCallback(() => active.current?.stop(), []);
  return { supported, listening, error, start, stop };
}
