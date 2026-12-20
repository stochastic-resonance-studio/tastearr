import { useEffect, useState } from "react";
import { setAppPassword, verifyAuth } from "../api";

export default function LoginGate({ children }: { children: React.ReactNode }) {
  const [status, setStatus] = useState<"checking" | "authorized" | "unauthorized">("checking");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(false);

  useEffect(() => {
    verifyAuth()
      .then((ok) => setStatus(ok ? "authorized" : "unauthorized"))
      .catch(() => setStatus("unauthorized"));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setAppPassword(password);
    const ok = await verifyAuth();
    if (ok) {
      setStatus("authorized");
      setError(false);
    } else {
      setError(true);
    }
  }

  if (status === "checking") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-bg text-fg-muted text-sm">
        Loading…
      </div>
    );
  }

  if (status === "unauthorized") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-bg">
        <form
          onSubmit={handleSubmit}
          className="w-80 rounded-lg border border-border bg-surface p-6 space-y-4 shadow-xs"
        >
          <h1 className="font-display text-lg font-semibold text-center text-fg tracking-tight">
            Tastearr
          </h1>
          <div className="space-y-1.5">
            <input
              type="password"
              aria-label="Password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-md border border-border bg-surface px-3 py-2 text-sm text-fg
                         placeholder:text-fg-faint hover:border-fg-faint focus:outline-hidden focus:ring-2
                         focus:ring-accent/50 focus:border-accent transition-colors"
            />
            {error && (
              <p className="text-sm text-status-banned text-center">Incorrect password</p>
            )}
          </div>
          <button
            type="submit"
            className="w-full rounded-md px-3 py-2 text-sm font-medium bg-accent text-accent-fg
                       hover:opacity-90 transition-opacity outline-hidden
                       focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-surface"
          >
            Unlock
          </button>
        </form>
      </div>
    );
  }

  return <>{children}</>;
}
