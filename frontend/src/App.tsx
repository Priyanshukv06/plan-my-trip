import { useEffect, useState } from "react";

type Health = { status: string; llm_provider: string; llm_configured: boolean };

/** Phase 0 placeholder: confirms the frontend can reach the FastAPI backend. */
export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/health", { signal: controller.signal })
      .then((res) => (res.ok ? (res.json() as Promise<Health>) : Promise.reject(res.status)))
      .then(setHealth)
      .catch(() => {
        if (!controller.signal.aborted) setError(true);
      });
    return () => controller.abort();
  }, []);

  return (
    <main>
      <h1>AI Trip Planner</h1>
      {error && <p role="alert">Backend not reachable.</p>}
      {!error && !health && <p>Checking backend…</p>}
      {health && (
        <p>
          Backend: {health.status} · LLM: {health.llm_provider} (
          {health.llm_configured ? "key configured" : "no API key"})
        </p>
      )}
    </main>
  );
}
