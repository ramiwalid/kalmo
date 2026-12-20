"use client";

import { onlineManager } from "@tanstack/react-query";
import { PersistQueryClientProvider } from "@tanstack/react-query-persist-client";
import { useEffect, useState, type ReactNode } from "react";
import { Toaster } from "sonner";
import { createClient, persistOptions, resume } from "@/lib/offline";
import { useViewportVars } from "@/lib/viewport";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(createClient);
  useViewportVars();

  useEffect(() => {
    onlineManager.setOnline(navigator.onLine); // it assumes "online" until the first event
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js", { updateViaCache: "none" }).catch(() => {});
    }
  }, []);

  return (
    <PersistQueryClientProvider
      client={client}
      persistOptions={persistOptions}
      onSuccess={() => {
        // Not returned: the provider would hold every query until it settles, which offline is never.
        void resume(client);
      }}
    >
      {children}
      <Toaster
        theme="dark"
        position="top-center"
        offset={{ top: "calc(env(safe-area-inset-top, 0px) + 12px)" }}
        mobileOffset={{ top: "calc(env(safe-area-inset-top, 0px) + 12px)" }}
        toastOptions={{ style: { background: "#1c1c27", border: "1px solid #383848", color: "#f8f8fc" } }}
      />
    </PersistQueryClientProvider>
  );
}
