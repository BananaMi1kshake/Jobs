import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";
import { Collection } from "./collection";

import { Tools, Inspector, Settings, api } from "./tools";
type Employer = {
  id: number;
  name: string;
  source: string;
  identifier: string;
  enabled: boolean;
  verification: string;
  attempted_at: string | null;
  failures: number;
  last_count: number | null;
  decision: string | null;
  business: string | null;
  industries: string;
  outcome: string | null;
  success: string | null;
  error: string | null;
};
type Vacancy = {
  id: number;
  name: string;
  title: string;
  function: string;
  industries: string;
  conflict: boolean;
  location: string;
  source: string;
  discovered: string;
  status: string;
  apply: string;
  geography: string;
  evidence: string[];
  area: string;
  level: string;
  fit: { role: string; level: string; evidence: string; trigger: string };
  application: Record<string, string>;
  blocked: boolean;
  answers: Record<
    number,
    {
      stale: boolean;
      score: number;
      cv: string;
      recommendation: string;
      date: string;
      eligibility: string;
      gaps: string[];
    }
  >;
};
type Run = {
  id: number;
  started: string;
  finished: string | null;
  status: string;
  attempted: number;
  successful: number;
  failed: number;
  retrieved: number;
  new: number;
  updated: number;
  requests: number | null;
  responses_ok: number;
  unchanged: number;
  prevented: number;
  closed: number;
  unique_count: number;
  duration_ms: number | null;
  potential: number;
};
type Source = {
  id: number;
  run_id: number;
  name: string;
  source: string;
  status: string;
  http: number | null;
  milliseconds: number;
  retrieved: number;
  error: string | null;
};
type Dashboard = {
  daily: {
    open: number;
    relevant: number;
    worldwide: number;
    kazakhstan: number;
    new: number;
    monitored: number;
    last: string | null;
  };
  first_run: boolean;
  overview: Record<string, Record<string, number>>;
  coverage: Record<string, number>;
  employers: Employer[];
  vacancies: Vacancy[];
  runs: Run[];
  sources: Source[];
};

const date = (s?: string | null) =>
  s ? s.slice(0, 16).replace("T", " ") + " UTC" : "—";
function Table({
  headers,
  children,
  empty,
}: {
  headers: string;
  children: React.ReactNode[];
  empty: string;
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {headers.split("|").map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
      {!children.length && <p>{empty}</p>}
    </div>
  );
}
function App() {
  const [data, set] = useState<Dashboard>();
  const [error, fail] = useState(false);
  const [tab, select] = useState("Vacancies");
  const [q, search] = useState("");
  const [status, filter] = useState("");
  const [ats, setAts] = useState("");
  const [industry, setIndustry] = useState("");
  const [role, setRole] = useState("");
  const [geo, region] = useState("");
  const [settings, configure] = useState<Settings>({
    profiles: [],
    levels: [],
    areas: [],
    statuses: [],
  });
  const [pid, choose] = useState(0);
  const [selected, pick] = useState<number[]>([]);
  const [review, setReview] = useState("");
  const [level, setLevel] = useState("");
  const [msg, message] = useState("");
  async function run(job: () => Promise<unknown>) {
    try {
      message("Working…");
      const result = await job();
      message(typeof result === "string" ? result : JSON.stringify(result));
      await refresh();
    } catch (err) {
      message(String(err));
    }
  }
  async function refresh() {
    try {
      const res = await fetch("/api/dashboard");
      if (!res.ok) throw Error();
      set(await res.json());
      const config: Settings = await api("profiles");
      configure(config);
      choose(
        (old) =>
          old ||
          config.profiles.find((x) => x.name === "Gaming Industry CV")?.id ||
          config.profiles[0]?.id,
      );
      fail(false);
    } catch {
      fail(true);
    }
  }
  useEffect(() => {
    void refresh();
  }, []);
  const {
    employers = [],
    vacancies = [],
    runs = [],
    sources = [],
  } = data ?? {};
  const latest = runs[0];
  const daily = data?.daily;
  const stats = {
    "Open vacancies": daily?.open,
    "Professionally relevant": daily?.relevant,
    "Explicitly worldwide": daily?.worldwide,
    "Kazakhstan compatible": daily?.kazakhstan,
    "New in latest collection": daily?.new,
    "Monitored employers": daily?.monitored,
    "Last successful collection": date(daily?.last),
  };
  const diagnostics = {
    ...data?.coverage,
    "Remote mentions": data?.overview?.["remote mention"]?.True ?? 0,
    Worldwide: data?.overview?.geography?.worldwide ?? 0,
    Kazakhstan: data?.overview?.geography?.kazakhstan ?? 0,
    "Open roles": vacancies.filter((v) => v.status === "open").length,
    "Checked successfully": latest?.successful,
    "Failed checks": latest?.failed,
    "New roles": latest?.new,
    "Last run": date(latest?.started),
  };
  const matches = (...items: string[]) =>
    items.join(" ").toLowerCase().includes(q.toLowerCase());
  const filtered = vacancies.filter(
    (v) =>
      (!level || v.level === level) &&
      (!review ||
        (review === "Not analyzed"
          ? !v.answers[pid] || v.answers[pid].stale
          : review === "Previously applied"
            ? !!v.application.applied ||
              [
                "Applied",
                "Interview",
                "Offer",
                "Withdrawn",
                "Rejected",
              ].includes(v.application.status)
            : v.application.status === review)) &&
      matches(v.name, v.title, v.location, v.source) &&
      (!ats || v.source.split(":")[0] === ats) &&
      (!industry || v.industries === industry) &&
      (!role || v.function === role) &&
      (!status || status === v.status) &&
      (!geo || geo === v.area),
  );
  return (
    <main>
      <header>
        <strong>
          <span>◈</span> GameCareer
        </strong>
        <button onClick={refresh}>↻ Reload dashboard</button>
      </header>
      <h1>Vacancy overview</h1>
      {error ? (
        <p role="alert">Cannot load data. Check the API and refresh.</p>
      ) : !data ? (
        <p>Loading registry…</p>
      ) : (
        <>
          <Collection
            first={data.first_run}
            attempted={runs.some((r) => r.attempted > 0)}
            refresh={refresh}
          />
          <section>
            {Object.entries(stats).map(([k, v]) => (
              <article key={k}>
                {k}
                <b>{v ?? "—"}</b>
              </article>
            ))}
          </section>
          <nav>
            {["Vacancies", "Employers", "Diagnostics"].map((t) => (
              <button
                key={t}
                aria-pressed={tab === t}
                onClick={() => {
                  select(t);
                  search("");
                }}
              >
                {t}
              </button>
            ))}
          </nav>
          {tab !== "Diagnostics" && (
            <aside>
              <input
                aria-label="Search"
                placeholder="Search…"
                value={q}
                onChange={(e) => search(e.target.value)}
              />
              {tab === "Vacancies" && (
                <>
                  <select
                    aria-label="Relevance"
                    value={level}
                    onChange={(e) => setLevel(e.target.value)}
                  >
                    <option value="">All relevance</option>
                    {settings.levels.map((l) => (
                      <option key={l}>{l}</option>
                    ))}
                  </select>
                  <select
                    aria-label="Review"
                    value={review}
                    onChange={(e) => setReview(e.target.value)}
                  >
                    <option value="">All reviews</option>
                    {["Not analyzed", "Previously applied", "Saved"].map(
                      (l) => (
                        <option key={l}>{l}</option>
                      ),
                    )}
                  </select>
                  <select
                    aria-label="System"
                    value={ats}
                    onChange={(e) => setAts(e.target.value)}
                  >
                    <option value="">All systems</option>
                    {[...new Set(vacancies.map((v) => v.source.split(":")[0]))]
                      .sort()
                      .map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                  </select>
                  <select
                    aria-label="Industry"
                    value={industry}
                    onChange={(e) => setIndustry(e.target.value)}
                  >
                    <option value="">All industries</option>
                    {[...new Set(vacancies.map((v) => v.industries))]
                      .sort()
                      .map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                  </select>
                  <select
                    aria-label="Function"
                    value={role}
                    onChange={(e) => setRole(e.target.value)}
                  >
                    <option value="">All functions</option>
                    {[...new Set(vacancies.map((v) => v.function))]
                      .sort()
                      .map((s) => (
                        <option key={s}>{s}</option>
                      ))}
                  </select>
                  <select
                    aria-label="Status"
                    value={status}
                    onChange={(e) => filter(e.target.value)}
                  >
                    <option value="">All statuses</option>
                    {["open", "potentially closed", "closed", "unverified"].map(
                      (s) => (
                        <option key={s}>{s}</option>
                      ),
                    )}
                  </select>
                  <select
                    aria-label="Eligibility"
                    value={geo}
                    onChange={(e) => region(e.target.value)}
                  >
                    <option value="">All locations</option>
                    {[...new Set(settings.areas)].map((g) => (
                      <option key={g}>{g}</option>
                    ))}
                  </select>
                </>
              )}
            </aside>
          )}
          {tab === "Vacancies" && (
            <>
              <Tools
                {...{ settings, pid, choose, selected, run }}
                ids={filtered.map((v) => v.id)}
              />
              <output>{msg}</output>
              <h2>{filtered.length} matching roles</h2>
            </>
          )}
          {tab === "Vacancies" ? (
            <Table
              headers="Company|Position|Imported ChatGPT · selected CV|Location|Preliminary eligibility|Source|Discovered|Status|Link"
              empty={
                vacancies.length
                  ? "No matching roles"
                  : "No vacancies collected. See Diagnostics for source results."
              }
            >
              {filtered.map((v) => (
                <tr key={v.id}>
                  <td>
                    <label>
                      <input
                        type="checkbox"
                        checked={selected.includes(v.id)}
                        onChange={(e) =>
                          pick(
                            e.target.checked
                              ? [...selected, v.id]
                              : selected.filter((x) => x !== v.id),
                          )
                        }
                      />
                      {v.name}
                    </label>
                  </td>
                  <td>
                    <b>{v.title}</b>
                    <div>
                      {v.level} · {v.fit.role}
                    </div>
                    <small>
                      {v.fit.trigger} · {v.fit.evidence}
                    </small>
                    <Inspector
                      vid={v.id}
                      app={v.application}
                      level={v.level}
                      area={v.area}
                      settings={settings}
                      run={run}
                    />
                  </td>
                  <td>
                    {v.answers[pid] ? (
                      <details>
                        <summary>
                          {v.answers[pid].stale ? "Stale · " : ""}
                          {v.answers[pid].score}/100 ·{" "}
                          {v.answers[pid].eligibility} ·{" "}
                          {v.blocked
                            ? "Excluded"
                            : v.answers[pid].recommendation}
                        </summary>
                        {v.answers[pid].cv} · {date(v.answers[pid].date)}
                        <pre>{JSON.stringify(v.answers[pid], null, 2)}</pre>
                      </details>
                    ) : (
                      "Awaiting analysis"
                    )}
                  </td>
                  <td>{v.location || "—"}</td>
                  <td>
                    <details>
                      <summary>
                        {v.area}
                        {v.conflict ? " ⚠ review" : ""}
                      </summary>
                      {v.evidence.join(" ")}
                    </details>
                  </td>
                  <td>{v.source}</td>
                  <td>{date(v.discovered)}</td>
                  <td>
                    {v.blocked && <div>Excluded from export</div>}
                    {v.status} · {v.application.status || "Not reviewed"}
                  </td>
                  <td>
                    {v.apply && (
                      <a href={v.apply} target="_blank" rel="noreferrer">
                        {v.blocked ? "Source" : "Apply"} ↗
                      </a>
                    )}
                  </td>
                </tr>
              ))}
            </Table>
          ) : tab === "Employers" ? (
            <Table
              headers="Company|Industry|System|Verification|Latest outcome|Monitoring|Review|Last attempt|Last success|Vacancies|Consecutive failures|Current error"
              empty="No matching employers"
            >
              {employers
                .filter((e) =>
                  matches(
                    e.name,
                    e.source,
                    e.verification,
                    e.industries,
                    e.outcome ?? "",
                  ),
                )
                .map((e) => (
                  <tr key={e.id}>
                    <td>{e.name}</td>
                    <td>{e.industries || "—"}</td>
                    <td>
                      {e.source || "—"} {e.identifier}
                    </td>
                    <td>{e.verification}</td>
                    <td>{e.outcome || "—"}</td>
                    <td>{e.enabled ? "Enabled" : "Off"}</td>
                    <td>{e.decision ?? "—"}</td>
                    <td>{date(e.attempted_at)}</td>
                    <td>{date(e.success)}</td>
                    <td>{e.last_count ?? "—"}</td>
                    <td>{e.failures ?? "—"}</td>
                    <td className="error">{e.error}</td>
                  </tr>
                ))}
            </Table>
          ) : (
            <>
              <h2>Collection and source statistics</h2>
              <section>
                {Object.entries(diagnostics).map(([k, v]) => (
                  <article key={k}>
                    {k}
                    <b>{v ?? "—"}</b>
                  </article>
                ))}
              </section>
              <details>
                <summary>Open vacancy breakdown</summary>
                <section>
                  {[
                    "ats",
                    "function",
                    "geography",
                    "language",
                    "contradictory",
                  ].map((k) => (
                    <article key={k}>
                      <strong>{k}</strong>
                      {Object.entries(data.overview?.[k] ?? {}).map(
                        ([v, n]) => (
                          <div key={v}>
                            {v} · {n}
                          </div>
                        ),
                      )}
                    </article>
                  ))}
                </section>
              </details>
              <h2>Run history</h2>
              <Table
                headers="Run|Start|Status|Attempted|Passed|Failed|Skipped|Requests|HTTP 2xx|Request failures|Raw|Unique|New|Updated|Unchanged|Duplicates prevented|Newly missing|Closed|Duration (ms)"
                empty="No runs"
              >
                {runs.map((r) => (
                  <tr key={r.id}>
                    {[
                      r.id,
                      date(r.started),
                      r.status,
                      r.attempted,
                      r.successful,
                      r.failed,
                      sources.filter(
                        (s) => s.run_id === r.id && s.status === "skipped",
                      ).length,
                      r.requests,
                      r.responses_ok,
                      r.requests == null ? null : r.requests - r.responses_ok,
                      r.retrieved,
                      r.unique_count,
                      r.new,
                      r.updated,
                      r.unchanged,
                      r.prevented,
                      r.potential,
                      r.closed,
                      r.duration_ms,
                    ].map((x, i) => (
                      <td key={i}>{x ?? "—"}</td>
                    ))}
                  </tr>
                ))}
              </Table>
              <h2>Source checks</h2>
              <Table
                headers="Run|Company|Source|Status|HTTP|ms|Retrieved|Error"
                empty="No checks"
              >
                {sources.map((s) => (
                  <tr key={s.id}>
                    <td>{s.run_id}</td>
                    <td>{s.name}</td>
                    <td>{s.source}</td>
                    <td>{s.status}</td>
                    <td>{s.http ?? "—"}</td>
                    <td>{s.milliseconds}</td>
                    <td>{s.retrieved}</td>
                    <td className="error">{s.error}</td>
                  </tr>
                ))}
              </Table>
            </>
          )}
        </>
      )}
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
