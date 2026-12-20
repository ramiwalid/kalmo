"use client";

import { Keyboard, Loader2, ScanBarcode } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Food } from "@/lib/api";
import { useOnline } from "@/lib/hooks";
import { Button } from "../ui/button";
import { Input } from "../ui/field";

type Detected = { rawValue: string; format: string };
type Detector = { detect: (source: HTMLVideoElement) => Promise<Detected[]> };

const FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"] as const;

/** Chrome on Android has a built-in reader; Safari doesn't, so it gets ZXing in WebAssembly. */
async function detector(): Promise<Detector> {
  const native = (globalThis as { BarcodeDetector?: new (o: object) => Detector }).BarcodeDetector;
  if (native) {
    const supported: string[] =
      (await (native as unknown as { getSupportedFormats?: () => Promise<string[]> })
        .getSupportedFormats?.()
        .catch(() => [])) ?? [];
    if (FORMATS.every((f) => supported.includes(f))) return new native({ formats: FORMATS });
  }
  const { BarcodeDetector, prepareZXingModule } = await import("barcode-detector/ponyfill");
  prepareZXingModule({
    overrides: {
      locateFile: (path: string, prefix: string) =>
        path.endsWith(".wasm") ? `/zxing/${path}` : prefix + path,
    },
  });
  return new BarcodeDetector({ formats: [...FORMATS] });
}

/** UPC-E is a shortened UPC-A; product databases store the long form. */
export function expandUpcE(code: string): string {
  if (!/^[01]\d{7}$/.test(code)) return code;
  const [s, d1, d2, d3, d4, d5, d6, check] = code;
  const body =
    d6 <= "2"
      ? `${d1}${d2}${d6}0000${d3}${d4}${d5}`
      : d6 === "3"
        ? `${d1}${d2}${d3}00000${d4}${d5}`
        : d6 === "4"
          ? `${d1}${d2}${d3}${d4}00000${d5}`
          : `${d1}${d2}${d3}${d4}${d5}0000${d6}`;
  return `${s}${body}${check}`;
}

type Status = "starting" | "scanning" | "denied" | "unsupported";

/** The camera, reading until it sees a product barcode. Typing the number works too. */
function Camera({ onCode }: { onCode: (code: string) => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [status, setStatus] = useState<Status>("starting");
  const done = useRef(onCode);
  useEffect(() => {
    done.current = onCode;
  }, [onCode]);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let timer = 0;
    let stopped = false;
    (async () => {
      if (!navigator.mediaDevices?.getUserMedia) return setStatus("unsupported");
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 } },
          audio: false,
        });
      } catch {
        return setStatus("denied");
      }
      if (stopped || !video.current) return stream.getTracks().forEach((t) => t.stop());
      video.current.srcObject = stream;
      await video.current.play().catch(() => {});
      let reader: Detector;
      try {
        reader = await detector();
      } catch {
        return setStatus("unsupported");
      }
      setStatus("scanning");
      const tick = async () => {
        if (stopped || !video.current) return;
        if (video.current.readyState >= 2) {
          const found = await reader.detect(video.current).catch(() => [] as Detected[]);
          const hit = found.find((b) => /^\d{8,14}$/.test(b.rawValue));
          if (hit && !stopped) {
            stopped = true;
            navigator.vibrate?.(40);
            done.current(hit.format === "upc_e" ? expandUpcE(hit.rawValue) : hit.rawValue);
            return;
          }
        }
        timer = window.setTimeout(tick, 120);
      };
      void tick();
    })();
    return () => {
      stopped = true;
      clearTimeout(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  if (status === "denied" || status === "unsupported") {
    return (
      <p className="rounded-2xl border border-dashed border-input px-4 py-6 text-center text-sm text-muted-foreground">
        {status === "denied"
          ? "Camera access is off for this app. Allow it in your browser's settings, or type the number below."
          : "This browser can't use the camera here. Type the number under the barcode instead."}
      </p>
    );
  }
  return (
    <div className="relative aspect-[4/3] overflow-hidden rounded-2xl border bg-black">
      <video ref={video} playsInline muted className="size-full object-cover" />
      {/* A guide for where the barcode goes. */}
      <div
        aria-hidden
        className="absolute inset-x-[12%] top-1/2 h-[34%] -translate-y-1/2 rounded-xl border-2 border-white/80 shadow-[0_0_0_100vmax_rgba(0,0,0,0.35)]"
      />
      <p className="absolute inset-x-0 bottom-3 text-center text-sm text-white/90">
        {status === "starting" ? "Starting the camera…" : "Point at the barcode"}
      </p>
    </div>
  );
}

type Result =
  | { kind: "idle" }
  | { kind: "looking"; code: string }
  | { kind: "missing"; code: string }
  | { kind: "error"; message: string };

/**
 * Scan, look the code up, and hand back the food. When nobody knows the product, `onMissing`
 * (if given) lets the user add it from the label, keeping the barcode for next time.
 */
export function BarcodeScanner({
  onFound,
  onMissing,
  onCancel,
}: {
  onFound: (food: Food) => void;
  onMissing?: (code: string) => void;
  onCancel: () => void;
}) {
  const online = useOnline();
  const [result, setResult] = useState<Result>({ kind: "idle" });
  const [typed, setTyped] = useState("");
  const [attempt, setAttempt] = useState(0);

  const look = async (raw: string) => {
    const code = raw.replace(/\D/g, "");
    if (code.length < 6) return;
    setResult({ kind: "looking", code });
    try {
      onFound(await api.get<Food>(`/foods/barcode/${code}`));
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setResult({ kind: "missing", code });
      else setResult({ kind: "error", message: e instanceof Error ? e.message : "That didn't work." });
    }
  };
  const again = () => {
    setResult({ kind: "idle" });
    setAttempt((a) => a + 1);
  };

  if (!online) {
    return (
      <div className="grid gap-3">
        <p className="text-sm text-muted-foreground">Barcodes are looked up online. Reconnect to scan.</p>
        <Button variant="secondary" onClick={onCancel}>
          Back to search
        </Button>
      </div>
    );
  }
  return (
    <div className="grid gap-4">
      {result.kind === "idle" && <Camera key={attempt} onCode={look} />}
      {result.kind === "looking" && (
        <p className="flex items-center gap-2 py-6 text-muted-foreground" role="status">
          <Loader2 className="size-4 animate-spin" /> Looking up {result.code}…
        </p>
      )}
      {result.kind === "missing" && (
        <div className="grid gap-3 rounded-2xl border border-dashed border-input p-4" role="status">
          <p className="font-medium">We don&apos;t know this product yet</p>
          <p className="text-sm text-muted-foreground">
            {onMissing
              ? "Add it from the nutrition label once, and scanning it finds it from then on."
              : "Search for it by name instead."}{" "}
            <span className="tabular-nums">({result.code})</span>
          </p>
          <div className="flex flex-wrap gap-2">
            {onMissing && <Button onClick={() => onMissing(result.code)}>Add from the label</Button>}
            <Button variant="secondary" onClick={again}>
              Scan again
            </Button>
          </div>
        </div>
      )}
      {result.kind === "error" && (
        <div className="grid justify-items-start gap-3" role="alert">
          <p className="text-sm text-muted-foreground">{result.message}</p>
          <Button variant="secondary" onClick={again}>
            Try again
          </Button>
        </div>
      )}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void look(typed);
        }}
      >
        <div className="relative flex-1">
          <Keyboard className="pointer-events-none absolute top-3.5 left-3.5 size-4 text-muted-foreground" />
          <Input
            inputMode="numeric"
            autoComplete="off"
            aria-label="Barcode number"
            placeholder="Or type the number"
            value={typed}
            onChange={(e) => setTyped(e.target.value.replace(/\D/g, "").slice(0, 14))}
            className="pl-10 tabular-nums"
          />
        </div>
        <Button type="submit" variant="secondary" disabled={typed.length < 6 || result.kind === "looking"}>
          Look up
        </Button>
      </form>
      <Button variant="ghost" onClick={onCancel}>
        Back to search
      </Button>
    </div>
  );
}

/** The scan button beside a search field. */
export function ScanButton({ onClick }: { onClick: () => void }) {
  return (
    <Button
      variant="secondary"
      size="icon"
      aria-label="Scan a barcode"
      title="Scan a barcode"
      onClick={onClick}
      className="size-12 shrink-0 rounded-2xl"
    >
      <ScanBarcode className="!size-5" />
    </Button>
  );
}
