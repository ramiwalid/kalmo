"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, type Me } from "@/lib/api";
import { forget } from "@/lib/offline";
import { Logo } from "./logo";
import { Button } from "./ui/button";
import { Field, Input } from "./ui/field";

export function LoginScreen() {
  const client = useQueryClient();
  const router = useRouter();
  const [joining, setJoining] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const enter = useMutation<Me, Error>({
    mutationFn: () => api.post<Me>(joining ? "/auth/register" : "/auth/login", { email, password }),
    onSuccess: async (me) => {
      await forget(client); // never show a previous account's data
      client.setQueryData(["me"], me);
      router.replace(me.profile ? "/" : "/setup");
    },
    onError: () => {}, // shown in the form
  });

  return (
    <main className="mx-auto grid min-h-dvh w-full max-w-sm content-center gap-6 px-5 py-10">
      <div>
        <Logo className="mb-4 size-10" />
        <h1 className="text-2xl font-semibold">{joining ? "Create your account" : "Sign in to Trendline"}</h1>
        <p className="mt-1 text-muted-foreground">Nutrition targets that adjust to your real expenditure.</p>
      </div>
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          enter.mutate();
        }}
      >
        <Field label="Email">
          {(id) => (
            <Input
              id={id}
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          )}
        </Field>
        <Field label="Password" hint={joining ? "At least 8 characters." : undefined}>
          {(id) => (
            <Input
              id={id}
              type="password"
              required
              minLength={8}
              autoComplete={joining ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          )}
        </Field>
        {enter.error && (
          <p role="alert" className="text-sm text-over">
            {enter.error.message}
          </p>
        )}
        <Button type="submit" size="lg" disabled={enter.isPending}>
          {joining ? "Create account" : "Sign in"}
        </Button>
      </form>
      <Button
        variant="ghost"
        onClick={() => {
          setJoining(!joining);
          enter.reset();
        }}
      >
        {joining ? "I already have an account" : "Create an account"}
      </Button>
    </main>
  );
}
