"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Me } from "@/lib/api";
import { Button } from "../ui/button";
import { AuthLayout } from "./auth-layout";
import { EmailField, FormError, PasswordField, TextLink, useEnter } from "./parts";

export function LoginScreen() {
  const enter = useEnter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation<Me, Error>({
    mutationFn: () => api.post<Me>("/auth/login", { email, password }),
    onSuccess: enter,
    onError: () => {}, // shown in the form
  });

  return (
    <AuthLayout
      title="Log in"
      footer={
        <>
          New to Kalmo? <TextLink href="/signup">Create an account</TextLink>
        </>
      }
    >
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          login.mutate();
        }}
      >
        <EmailField value={email} onValue={setEmail} />
        <PasswordField value={password} onValue={setPassword} />
        <TextLink
          href="/forgot-password"
          className="justify-self-end text-sm font-normal text-muted-foreground"
        >
          Forgot your password?
        </TextLink>
        <FormError error={login.error} />
        <Button type="submit" disabled={login.isPending}>
          Log in
        </Button>
      </form>
    </AuthLayout>
  );
}
