"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Me, type Registration } from "@/lib/api";
import { Button } from "../ui/button";
import { Field, Input } from "../ui/field";
import { AuthLayout } from "./auth-layout";
import { EmailField, FormError, PasswordField, TextLink, useEnter } from "./parts";

export function SignupScreen() {
  const enter = useEnter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const signup = useMutation<Me, Error>({
    mutationFn: () =>
      api.post<Me>("/auth/register", { email, password, signup_code: code } satisfies Registration),
    onSuccess: enter,
    onError: () => {}, // shown in the form
  });

  return (
    <AuthLayout
      title="Create your account"
      intro="Next, a few questions to set your first targets."
      footer={
        <>
          Already have an account? <TextLink href="/login">Log in</TextLink>
        </>
      }
    >
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          signup.mutate();
        }}
      >
        <EmailField value={email} onValue={setEmail} />
        <PasswordField fresh value={password} onValue={setPassword} />
        <Field label="Sign-up code" hint="You need one to join. Ask the person who runs Kalmo.">
          {(id) => (
            <Input
              id={id}
              required
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          )}
        </Field>
        <FormError error={signup.error} />
        <Button type="submit" className="mt-1" disabled={signup.isPending}>
          Create account
        </Button>
      </form>
    </AuthLayout>
  );
}
