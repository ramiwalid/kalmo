"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "../ui/button";
import { AuthLayout } from "./auth-layout";
import { EmailField, FormError, TextLink } from "./parts";

export function ForgotScreen() {
  const [email, setEmail] = useState("");
  const send = useMutation<unknown, Error>({
    mutationFn: () => api.post("/auth/forgot", { email }),
    onError: () => {}, // shown in the form
  });
  const back = <TextLink href="/login">Back to log in</TextLink>;

  if (send.isSuccess)
    return (
      <AuthLayout
        title="Check your email"
        intro={
          <>
            If <span className="break-words text-foreground">{email}</span> has an account, a link to choose a
            new password is on its way. It works for an hour.
          </>
        }
        footer={back}
      >
        <p className="mb-4 text-sm text-muted-foreground">
          Nothing after a few minutes? Look in your spam folder.
        </p>
        <Button variant="secondary" className="w-full" onClick={() => send.reset()}>
          Try another email
        </Button>
      </AuthLayout>
    );

  return (
    <AuthLayout
      title="Reset your password"
      intro="Enter your account's email and we'll send you a link to choose a new one."
      footer={back}
    >
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          send.mutate();
        }}
      >
        <EmailField value={email} onValue={setEmail} />
        <FormError error={send.error} />
        <Button type="submit" className="mt-1" disabled={send.isPending}>
          {send.isPending ? "Sending" : "Send the link"}
        </Button>
      </form>
    </AuthLayout>
  );
}
