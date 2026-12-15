import React, { useEffect, useRef, useState } from "react";

const labels = {
  full: "Refresh all enabled sources",
  due: "Refresh due sources",
  failed: "Retry failed sources",
  verify: "Verify enabled sources",
  activate: "Verify and activate eligible sources",
};
type Action = keyof typeof labels;
type Job = {
  id: string;
  action: Action;
  status: string;
  total: number;
  attempted: number;
  successful: number;
  failed: number;
  skipped: number;
  retrieved: number;
  new: number;
  activated: number;
  seconds: number;
  message: string;
};
type State = { operation: Job; token: string; launcher: string | null };

export function Collection({
  first,
  attempted,
  refresh,
}: {
  first: boolean;
  attempted: boolean;
  refresh: () => Promise<void>;
}) {
  const [state, set] = useState<State>();
  const [error, fail] = useState("");
  const [sending, send] = useState(false);
  const generation = useRef(0);
  const previous = useRef<string | undefined>(undefined);
  const job = state?.operation;
  const running = job?.status === "running";
  useEffect(() => {
    if (sending) return;
    let cancelled = false;
    let timer: number;
    async function poll() {
      const request = generation.current;
      let delay = 5000;
      try {
        const result = await fetch("/api/operations", { cache: "no-store" });
        if (!result.ok) throw Error();
        const next: State = await result.json();
        if (cancelled || request !== generation.current) return;
        const active = next.operation.status === "running";
        if (active) delay = 1000;
        set(next);
        fail((old) => (old.startsWith("Connection") ? "" : old));
        if (
          !active &&
          next.operation.id &&
          previous.current !== undefined &&
          previous.current !== next.operation.id
        ) {
          void refresh();
        }
        previous.current = active ? "running" : next.operation.id || "idle";
      } catch {
        if (!cancelled)
          fail("Connection interrupted. Checking the local service again…");
      } finally {
        if (!cancelled) timer = window.setTimeout(poll, delay);
      }
    }
    void poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [sending]);
  async function start(action: Action | "reveal") {
    if (!state || sending) return;
    if (
      action === "activate" &&
      !window.confirm(
        "Check eligible inactive sources and enable only those that pass verification? Mixed and excluded employers stay off.",
      )
    )
      return;
    generation.current++;
    send(true);
    fail("");
    try {
      const result = await fetch("/api/operations", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-GameCareer-Token": state.token,
        },
        body: JSON.stringify({ action }),
      });
      const body = await result.json();
      if (!result.ok) throw Error(body.detail || "Could not start operation.");
      if (action !== "reveal") {
        previous.current = "running";
        set({ ...state, operation: body });
      }
    } catch (err) {
      fail(String(err));
    } finally {
      send(false);
    }
  }
  return (
    <div className={"collection" + (first ? " first" : "")}>
      {first && (
        <>
          <h2>
            {attempted
              ? "No vacancies collected yet"
              : "Your employer registry is installed"}
          </h2>
          <div>
            {attempted
              ? "Check the results below or retry failed sources."
              : "The registry is ready. Start your first collection to bring vacancies into this dashboard."}{" "}
            Verification checks sources without importing jobs.
          </div>
        </>
      )}
      <div className="actions">
        {(Object.keys(labels) as Action[]).map((action) => (
          <button
            key={action}
            className={action === "full" ? "primary" : ""}
            disabled={!state || running || sending}
            onClick={() => start(action)}
          >
            {first && action === "full" && !attempted
              ? "Start first collection"
              : labels[action]}
          </button>
        ))}
      </div>
      {job && job.status !== "idle" && (
        <div className="progress" role="status">
          <strong>
            {labels[job.action]} · {job.status} · {job.seconds}s
          </strong>
          <div>{job.message}</div>
          {running && (
            <progress
              aria-label="Sources processed"
              max={job.total || 1}
              value={job.total ? job.attempted + job.skipped : undefined}
            />
          )}
          <div className="counts">
            <span>
              {job.attempted + job.skipped} of {job.total} processed
            </span>
            <span>{job.attempted} attempted</span>
            <span>{job.successful} successful</span>
            <span>{job.failed} failed</span>
            <span>{job.skipped} skipped</span>
            <span>{job.retrieved} retrieved</span>
            <span>{job.new} new</span>
            {job.action === "activate" && (
              <span>{job.activated} activated</span>
            )}
          </div>
          {running && (
            <small>
              Browsing stays available. Wait for completion before saving edits
              or stopping the app.
            </small>
          )}
        </div>
      )}
      {error && <div role="alert">{error}</div>}
      {state?.launcher && (
        <div className="launcher">
          <small>{state.launcher}</small>
          <button disabled={sending} onClick={() => start("reveal")}>
            Reveal app in Finder
          </button>
        </div>
      )}
    </div>
  );
}
