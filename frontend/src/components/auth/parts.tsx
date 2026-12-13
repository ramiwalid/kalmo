"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Eye, EyeOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ComponentProps } from "react";
import type { Me } from "@/lib/api";
import { forget } from "@/lib/offline";
import { cn } from "@/lib/utils";
import { Field, Input } from "../ui/field";

/** Tall enough to tap, without moving the text around it. */
export const TextLink = ({ className, ...props }: ComponentProps<typeof Link>) => (
  <Link
    className={cn(
      "-my-3 inline-flex min-h-11 items-center rounded font-medium text-foreground underline-offset-4 hover:underline",
      className,
    )}
    {...props}
  />
);

export const EmailField = ({ value, onValue }: { value: string; onValue: (v: string) => void }) => (
  <Field label="Email">
    {(id) => (
      <Input
        id={id}
        type="email"
        autoComplete="email"
        required
        value={value}
        onChange={(e) => onValue(e.target.value)}
      />
    )}
  </Field>
);

export function PasswordField({
  label = "Password",
  fresh,
  value,
  onValue,
}: {
  label?: string;
  /** Choosing one, not typing a known one. */
  fresh?: boolean;
  value: string;
  onValue: (v: string) => void;
}) {
  const [shown, setShown] = useState(false);
  const Icon = shown ? EyeOff : Eye;
  return (
    <Field label={label} hint={fresh ? "At least 8 characters." : undefined}>
      {(id) => (
        <div className="relative">
          <Input
            id={id}
            type={shown ? "text" : "password"}
            required
            minLength={8}
            autoComplete={fresh ? "new-password" : "current-password"}
            autoCapitalize="none"
            spellCheck={false}
            value={value}
            onChange={(e) => onValue(e.target.value)}
            className="pr-12"
          />
          <button
            type="button"
            aria-label={shown ? "Hide password" : "Show password"}
            onClick={() => setShown(!shown)}
            className="absolute inset-y-0 right-0 grid w-11 place-items-center rounded-lg text-muted-foreground hover:text-foreground"
          >
            <Icon className="size-4" />
          </button>
        </div>
      )}
    </Field>
  );
}

export const FormError = ({ error }: { error: Error | null }) =>
  error && (
    <p role="alert" className="text-sm text-over">
      {error.message}
    </p>
  );

/** Open the app as the person who just logged in, signed up or reset their password. */
export function useEnter() {
  const client = useQueryClient();
  const router = useRouter();
  return async (me: Me) => {
    await forget(client); // never show a previous account's data
    client.setQueryData(["me"], me);
    router.replace(me.profile ? "/" : "/setup");
  };
}
