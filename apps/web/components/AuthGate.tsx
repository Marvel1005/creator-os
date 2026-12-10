"use client";

import { useEffect, useState } from "react";
import { apiFetch, getToken, setToken } from "@/lib/api";

export default function AuthGate({ children }: { children: React.ReactNode }) {
  const [token, setTokenState] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setTokenState(getToken());
    setReady(true);
    const onUnauthorized = () => {
      setTokenState(null);
      setError("Session expired. Please sign in again.");
    };
    window.addEventListener("creatoros:unauthorized", onUnauthorized);
    return () => window.removeEventListener("creatoros:unauthorized", onUnauthorized);
  }, []);

  async function submit() {
    setBusy(true);
    setError("");
    try {
      const data = await apiFetch<{ access_token: string }>(`/auth/${mode}`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      setToken(data.access_token);
      setTokenState(data.access_token);
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) return null;
  if (token) return <>{children}</>;

  return (
    <main className="mx-auto max-w-md px-6 py-16">
      <h1 className="text-2xl font-semibold">CreatorOS AI</h1>
      <p className="mt-2 text-sm text-zinc-400">Sign in to use the AI tools.</p>
      <div className="mt-8 space-y-3">
        <input
          className="w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm"
          placeholder="email@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          className="w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm"
          placeholder="Password (min 8 characters)"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error && <p className="text-sm text-red-400">{error}</p>}
        <button
          className="w-full rounded-md bg-zinc-100 px-3 py-2 text-sm font-medium text-zinc-900 disabled:opacity-50"
          onClick={submit}
          disabled={busy || !email || password.length < 8}
        >
          {busy ? "Please wait..." : mode === "login" ? "Sign in" : "Create account"}
        </button>
        <button
          className="w-full text-sm text-zinc-400 underline"
          onClick={() => setMode(mode === "login" ? "register" : "login")}
        >
          {mode === "login" ? "Need an account? Register" : "Already registered? Sign in"}
        </button>
      </div>
    </main>
  );
}
