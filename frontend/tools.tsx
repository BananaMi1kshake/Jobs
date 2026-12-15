import React, { useState } from "react";
export type Person = {
  name: string;
  id: number;
  version: number;
  content_hash: string;
  preferences: Record<string, string>;
  [key: string]: unknown;
};
export type Settings = {
  profiles: Person[];
  levels: string[];
  areas: string[];
  statuses: string[];
};
type Actions = { run: (job: () => Promise<unknown>) => void };
export async function api(path: string, body?: unknown, method = "POST") {
  const res = await fetch(
    "/api/" + path,
    body === undefined
      ? {}
      : {
          method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await res.json();
  if (!res.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  return data;
}
function values(form: HTMLFormElement) {
  return Object.fromEntries(new FormData(form));
}
function Paste({
  label,
  submit,
  run,
}: { label: string; submit: (text: string) => Promise<unknown> } & Actions) {
  const [text, set] = useState("");
  return (
    <details>
      <summary>{label}</summary>
      <input
        type="file"
        accept=".json,.csv"
        onChange={async (e) => set((await e.target.files?.[0]?.text()) ?? "")}
      />
      <textarea
        aria-label={label}
        value={text}
        onChange={(e) => set(e.target.value)}
        rows={6}
      />
      <button
        onClick={() =>
          run(async () => {
            const data = await submit(text);
            set("");
            return data;
          })
        }
      >
        Import
      </button>
    </details>
  );
}
export function Tools({
  settings,
  pid,
  choose,
  ids,
  selected,
  run,
}: {
  settings: Settings;
  pid: number;
  choose: (id: number) => void;
  ids: number[];
  selected: number[];
} & Actions) {
  const p = settings.profiles.find((x) => x.id === pid);
  const [mode, setMode] = useState("filtered");
  const [size, setSize] = useState("20");
  if (!p) return null;
  const { preferences, id, version, content_hash, name, ...fields } = p;
  return (
    <div className="tools">
      <aside>
        <label>
          CV{" "}
          <select value={pid} onChange={(e) => choose(+e.target.value)}>
            {settings.profiles.map((x) => (
              <option key={x.id} value={x.id}>
                {x.name} · v{x.version}
              </option>
            ))}
          </select>
        </label>
        <select
          aria-label="Batch"
          value={mode}
          onChange={(e) => setMode(e.target.value)}
        >
          {["filtered", "selected", "unreviewed", "uncertain", "audit"].map(
            (m) => (
              <option key={m} value={m}>
                {m === "audit"
                  ? "Random excluded sample"
                  : m === "selected"
                    ? "Selected (" + selected.length + ")"
                    : m}
              </option>
            ),
          )}
        </select>
        <input
          aria-label="Batch size"
          type="number"
          min="1"
          max="50"
          value={size}
          onChange={(e) => setSize(e.target.value)}
        />
        <button
          onClick={() =>
            run(async () => {
              const data = await api("export", {
                profile_id: pid,
                mode,
                size: +size,
                ids: mode === "selected" ? selected : ids,
              });
              const link = document.createElement("a");
              link.href = URL.createObjectURL(
                new Blob([JSON.stringify(data)], {
                  type: "application/json",
                }),
              );
              link.download = "GameCareer-" + data.batch_id + ".json";
              link.click();
              setTimeout(() => URL.revokeObjectURL(link.href), 5000);
              return (
                "Exported " +
                data.vacancies.length +
                " roles. Review for personal data before attaching to ChatGPT."
              );
            })
          }
        >
          Export for ChatGPT
        </button>
      </aside>
      <Paste
        label="Import ChatGPT response · JSON"
        submit={(t) => api("import", JSON.parse(t))}
        run={run}
      />
      <details>
        <summary>Edit CV · {name}</summary>
        <form
          key={id + "-" + version}
          onSubmit={(e) => {
            e.preventDefault();
            const data = values(e.currentTarget);
            run(async () => {
              const list = (k: string) =>
                String(data[k]).split("\n").filter(Boolean);
              await api(
                "profiles/" + id,
                {
                  version,
                  ...Object.fromEntries(
                    Object.keys(fields).map((k) => [
                      k,
                      k === "summary" ? data[k] : list(k),
                    ]),
                  ),
                  preferences: Object.fromEntries(
                    Object.keys(preferences).map((k) => [k, data[k]]),
                  ),
                },
                "PUT",
              );
              return "Profile saved";
            });
          }}
        >
          Use one item per line. Enter only verified achievements. Omit names,
          contact details and personal identifiers from résumé text.
          {Object.entries({ ...fields, ...preferences }).map(([k, v]) => (
            <label key={k}>
              {k}
              <textarea
                rows={k === "resume" ? 6 : 2}
                name={k}
                defaultValue={Array.isArray(v) ? v.join("\n") : String(v ?? "")}
              />
            </label>
          ))}
          <button>Save profile</button>
        </form>
      </details>
      <details>
        <summary>Add a vacancy or external application</summary>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const data = values(form);
            run(async () => {
              const res = await api("manual", data);
              form.reset();
              return res;
            });
          }}
        >
          {[
            "employer",
            "title",
            "url",
            "location",
            "website",
            "careers",
            "applied",
            "notes",
          ].map((k) => (
            <label key={k}>
              {k === "applied" ? "Application date" : k}
              <input type={k === "applied" ? "date" : "text"} name={k} />
            </label>
          ))}
          <textarea
            aria-label="Description"
            placeholder="Paste full description"
            name="description"
          />
          <select name="status">
            <option value="">No status change</option>
            {settings.statuses.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
          <label>
            <input type="checkbox" name="reported" /> Previously reported
          </label>
          <label>
            <input type="checkbox" name="extract" /> Check one trusted public
            HTTPS JobPosting where permitted
          </label>
          <button>Add record</button>
        </form>
      </details>
      <Paste
        label="Import vacancies · CSV or JSON"
        submit={(text) => api("manual", { text })}
        run={run}
      />
    </div>
  );
}
export function Inspector({
  vid,
  settings,
  app,
  level,
  area,
  run,
}: {
  vid: number;
  settings: Settings;
  app: Record<string, string>;
  level: string;
  area: string;
} & Actions) {
  const [detail, set] = useState<Record<string, unknown>>();
  return (
    <details
      onToggle={(e) => {
        if (e.currentTarget.open)
          api("vacancy/" + vid)
            .then(set)
            .catch((err) => set({ error: String(err) }));
      }}
    >
      <summary>Full text & tracking</summary>
      {detail && (
        <>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const data = values(e.currentTarget);
              run(() => api("application/" + vid, data, "PUT"));
            }}
          >
            <select name="status" defaultValue={app.status}>
              {settings.statuses.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            {["applied", "url", "notes"].map((k) => (
              <label key={k}>
                {k}
                <input
                  name={k}
                  type={k === "applied" ? "date" : "text"}
                  defaultValue={app[k] || ""}
                />
              </label>
            ))}
            <button>Save status</button>
          </form>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const data = values(e.currentTarget);
              run(() => api("correction/" + vid, data, "PUT"));
            }}
          >
            <select name="level" defaultValue={level}>
              {settings.levels.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <select name="area" defaultValue={area}>
              {settings.areas.map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <input name="reason" placeholder="Reason for correction" required />
            <button>Correct</button>
            <button
              type="button"
              onClick={() => run(() => api("correction/" + vid, {}, "PUT"))}
            >
              Reset
            </button>
          </form>
        </>
      )}
      <pre>{String(detail?.description ?? "Loading…")}</pre>
      <details>
        <summary>Original and evidence</summary>
        <pre>
          {JSON.stringify({ ...detail, description: undefined }, null, 2)}
        </pre>
      </details>
    </details>
  );
}
