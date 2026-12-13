"use client";

import { useMutation } from "@tanstack/react-query";
import { useState, useSyncExternalStore } from "react";
import { api, type Me } from "@/lib/api";
import { Button } from "../ui/button";
import { AuthLayout } from "./auth-layout";
import { FormError, PasswordField, TextLink, useEnter } from "./parts";

const onHashChange = (notify: () => void) => {
  window.addEventListener("hashchange", notify);
  return () => window.removeEventListener("hashchange", notify);
};

export function ResetScreen() {
  const enter = useEnter();
  const [password, setPassword] = useState("");
  // The secret sits after the #, which browsers don't send to any server.
  const token = useSyncExternalStore(
    onHashChange,
    () => window.location.hash.slice(1),
    () => null,
  );
  const reset = useMutation<Me, Error>({
    mutationFn: () => api.post<Me>("/auth/reset", { token, password }),
    onSuccess: enter,
    onError: () => {}, // shown in the form
  });
  const again = <TextLink href="/forgot-password">Send a new link</TextLink>;

  if (token === "")
    return (
      <AuthLayout
        title="This link is incomplete"
        intro="Open the link from your email again, or ask for a new one."
      >
        <Button asChild className="w-full">
          <a href="/forgot-password">Send a new link</a>
        </Button>
      </AuthLayout>
    );

  return (
    <AuthLayout
      title="Choose a new password"
      intro="You'll be logged out on your other devices."
      footer={reset.error && again}
    >
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          reset.mutate();
        }}
      >
        <PasswordField label="New password" fresh value={password} onValue={setPassword} />
        <FormError error={reset.error} />
        <Button type="submit" className="mt-1" disabled={reset.isPending || !token}>
          Save and log in
        </Button>
      </form>
    </AuthLayout>
  );
}
