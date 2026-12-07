import { useEffect, useState } from "react";
import { api, type AppConfig, type RunResult, type ScriptMeta, type AssignmentDoc, type OutputFile } from "./api";
import { NOT_PRODUCTION, WHAT_THIS_PROVES, ARCHITECTURE, GLOSSARY } from "./education";

type Tab = "overview" | "phase1" | "phase2" | "outputs" | "assignment" | "source" | "architecture";

function SunIcon() { return (<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>); }
function MoonIcon() { return (<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>); }
function BookIcon() { return (<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true"><path d="M4 5a2 2 0 0 1 2-2h12v18H6a2 2 0 0 1-2-2z"/><path d="M8 3v18"/></svg>); }

function Badge({ children, tone = "slate" }: { children: React.ReactNode; tone?: "slate" | "green" | "red" | "amber" | "indigo" }) {
  const tones: Record<string, string> = {
    slate: "bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-200",
    green: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200",
    red: "bg-rose-100 text-rose-800 dark:bg-rose-900/40 dark:text-rose-200",
    amber: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200",
    indigo: "bg-brand-100 text-brand-800 dark:bg-brand-900/40 dark:text-brand-200",
  };
  return <span className={`badge ${tones[tone]}`}>{children}</span>;
}

function Code({ children }: { children: string }) {
  return <pre className="overflow-x-auto rounded-lg bg-slate-900 p-3 text-xs leading-relaxed text-slate-100 dark:bg-slate-950"><code className="font-mono">{children}</code></pre>;
}

function OutputPane({ result }: { result: RunResult }) {
  const ok = result.returncode === 0;
  return (
    <div className="mt-4 space-y-3" aria-live="polite">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={ok ? "green" : "red"}>returncode {result.returncode}</Badge>
        <Badge tone="green">real API (Src/.env, server-side)</Badge>
        <Badge tone="indigo">{result.duration_seconds}s</Badge>
        <Badge tone="slate">Src read-only</Badge>
      </div>
      <div className="grid gap-2 text-xs text-slate-600 dark:text-slate-300">
        <div><span className="font-semibold">script:</span> <code className="font-mono">{result.script}</code></div>
        <div><span className="font-semibold">saved written output file:</span> <code className="font-mono break-all">{result.output_file}</code></div>
        <div><span className="font-semibold">command:</span> <code className="font-mono break-all">{result.command}</code></div>
      </div>
      {result.underlying_api_call ? <div className="text-xs"><span className="font-semibold">underlying API call:</span> <code className="font-mono">{result.underlying_api_call}</code></div> : null}
      <h4 className="text-sm font-semibold">Output shown on screen (written file content returned to frontend)</h4>
      <Code>{result.output || "(no output)"}</Code>
      {result.stderr ? <details className="text-xs"><summary className="cursor-pointer font-semibold">stderr</summary><Code>{result.stderr}</Code></details> : null}
      {result.sections ? (
        <details className="text-xs" open>
          <summary className="cursor-pointer font-semibold">Phase-2 sections</summary>
          <div className="mt-2 space-y-2">
            <div><span className="font-semibold">User stories:</span><Code>{result.sections.user_stories || "(none)"}</Code></div>
            <div><span className="font-semibold">Product features:</span><Code>{result.sections.product_features || "(none)"}</Code></div>
            <div><span className="font-semibold">Engineering tasks:</span><Code>{result.sections.engineering_tasks || "(none)"}</Code></div>
            <div><span className="font-semibold">Failure summary:</span><Code>{result.sections.failure_summary || "(none)"}</Code></div>
          </div>
        </details>
      ) : null}
    </div>
  );
}

function NotProduction() {
  return (
    <div role="note" aria-label="not a production system" className="border-b border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-200">
      <strong>Not a production system.</strong> {NOT_PRODUCTION}
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState<Tab>("overview");
  const [dark, setDark] = useState<boolean>(() => window.matchMedia?.("(prefers-color-scheme: dark)").matches ?? false);
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [scripts, setScripts] = useState<ScriptMeta[]>([]);
  const [phase2, setPhase2] = useState<ScriptMeta | null>(null);

  const [err, setErr] = useState<string | null>(null);

  useEffect(() => { document.documentElement.classList.toggle("dark", dark); }, [dark]);

  useEffect(() => {
    api.config().then(setConfig).catch((e) => setErr(String(e)));
    api.scripts().then((s) => { setScripts(s.phase1); setPhase2(s.phase2); }).catch((e) => setErr(String(e)));
  }, []);

  const tabs: { id: Tab; label: string }[] = [
    { id: "overview", label: "Overview" },
    { id: "phase1", label: "Phase-1 scripts" },
    { id: "phase2", label: "Phase-2 workflow" },
    { id: "outputs", label: "Saved outputs" },
    { id: "assignment", label: "Assignment" },
    { id: "source", label: "Source" },
    { id: "architecture", label: "Architecture" },
  ];

  return (
    <div className="min-h-full">
      <NotProduction />
      <header className="border-b border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4">
          <div className="flex items-center gap-3">
            <span className="grid h-10 w-10 place-items-center rounded-lg bg-brand-600 text-white" aria-hidden="true">
              <BookIcon />
            </span>
            <div>
              <h1 className="text-lg font-bold leading-tight">Agentic Workflow Lab</h1>
              <p className="text-xs text-slate-500 dark:text-slate-400">University assignment · local-only educational prototype · NOT production</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {config ? (
              <>
                <Badge tone={config.has_api_key ? "green" : "amber"}>{config.has_api_key ? "API key: loaded (server-side)" : "no API key found"}</Badge>
                <Badge tone="slate">{config.chat_model}</Badge>
                <Badge tone="slate">{config.embedding_model}</Badge>
                <Badge tone="green">Src read-only</Badge>
              </>
            ) : <Badge tone="slate">connecting…</Badge>}
            <button className="btn-secondary" aria-label="Toggle dark mode" onClick={() => setDark((d) => !d)}>{dark ? <SunIcon /> : <MoonIcon />}</button>
          </div>
        </div>
        <nav className="mx-auto max-w-7xl px-4">
          <ul className="flex flex-wrap gap-1" role="tablist">
            {tabs.map((t) => (
              <li key={t.id} role="presentation">
                <button role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)}
                  className={`rounded-t-lg px-3 py-2 text-sm font-medium ${tab === t.id ? "bg-brand-600 text-white" : "text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"}`}>
                  {t.label}
                </button>
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {err ? <div role="alert" className="card mb-4 border-rose-300 bg-rose-50 p-4 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{err}</div> : null}

        {tab === "overview" ? <Overview config={config} /> : null}
        {tab === "phase1" ? <Phase1 scripts={scripts} /> : null}
        {tab === "phase2" ? <Phase2 meta={phase2} config={config} /> : null}
        {tab === "outputs" ? <Outputs /> : null}
        {tab === "assignment" ? <Assignment /> : null}
        {tab === "source" ? <Source /> : null}
        {tab === "architecture" ? <Architecture config={config} /> : null}
      </main>

      <footer className="mx-auto max-w-7xl px-4 py-8 text-center text-xs text-slate-500 dark:text-slate-400">
        Agentic Workflow Lab · local-only educational prototype · NOT a production system · Src is read-only and unchanged · API key never shown
      </footer>
    </div>
  );
}

function Overview({ config }: { config: AppConfig | null }) {
  return (
    <section className="space-y-6">
      <div className="card p-6">
        <h2 className="text-xl font-bold">What this proves</h2>
        <ul className="mt-3 list-disc space-y-2 pl-5 text-sm text-slate-700 dark:text-slate-300">
          {WHAT_THIS_PROVES.map((x, i) => <li key={i}>{x}</li>)}
        </ul>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <div className="card p-6">
          <h3 className="font-semibold">How it works</h3>
          <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">
            This <strong>frontend</strong> calls a tiny local <strong>FastAPI</strong> backend. The backend runs your
            <strong> existing Python scripts AS-IS, unmodified</strong> in a subprocess, captures <code className="font-mono">stdout</code>/
            <code className="font-mono">stderr</code>, <strong>writes output to a file inside WebUI</strong>, and returns that written output here.
            Nothing in <code className="font-mono break-all">Src</code> is changed; <code className="font-mono">Src</code> still works.
          </p>
        </div>
        <div className="card p-6">
          <h3 className="font-semibold">Keys, endpoint, model (non-secret)</h3>
          {config ? (
            <ul className="mt-2 space-y-1 text-sm text-slate-700 dark:text-slate-300">
              <li>API key loaded server-side: <strong>{config.has_api_key ? "yes" : "no"}</strong> (never shown)</li>
              <li>Source: <code className="font-mono">{config.key_source}</code></li>
              <li>Base URL: <code className="font-mono break-all">{config.base_url}</code></li>
              <li>Chat model: <code className="font-mono">{config.chat_model}</code></li>
              <li>Embedding model: <code className="font-mono">{config.embedding_model}</code></li>
              <li>Min acceptance score: <strong>{config.min_acceptance_score}</strong> / 10</li>
              <li>Runs scripts as-is; no offline mock; key read server-side from <code className="font-mono">Src/.env</code>.</li>
              <li>Src read-only: <strong>{String(config.srct_readonly)}</strong></li>
            </ul>
          ) : <p className="mt-2 text-sm text-slate-500">Loading…</p>}
        </div>
      </div>

      <div className="card p-6">
        <h3 className="font-semibold">Run it locally</h3>
        <Code>{`# Backend (reuses your unmodified Src scripts read-only)
cd "C:\\Pvt\\Ai masters\\Project-AI-Powered-Agentic-Workflow-for-Project-Management\\Bonus WebUI\\backend"
pip install -r requirements.txt            # tiny web layer
pip install -r "..\\..\\Src\\requirements.txt"   # openai, pandas, numpy, python-dotenv (once)
uvicorn app:app --host 127.0.0.1 --port 8000

# Frontend
cd "..\\frontend"
npm install
npm run dev                                  # http://127.0.0.1:5173

# Credentials stay in Src/.env (read-only, server-side): OPENAI_API_KEY, optional OPENAI_BASE_URL
# No WebUI .env needed; nothing secret is sent to the browser.`}</Code>
      </div>

      <div className="card p-6">
        <h3 className="font-semibold">Evaluator contract (from Src)</h3>
        <Code>{config?.evaluator_instructions ?? "VERDICT: YES or NO\nSCORE: 0-10\nCRITERIA: criterion-by-criterion feedback"}</Code>
      </div>

      <div className="card p-6">
        <h3 className="font-semibold">Glossary</h3>
        <dl className="mt-3 grid gap-3 md:grid-cols-2">
          {GLOSSARY.map((g) => (
            <div key={g.term} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
              <dt className="font-mono text-sm font-semibold text-brand-700 dark:text-brand-300">{g.term}</dt>
              <dd className="mt-1 text-sm text-slate-700 dark:text-slate-300">{g.def}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

function Phase1({ scripts }: { scripts: ScriptMeta[] }) {
  return (
    <section className="space-y-4">
      <div className="card p-5">
        <h2 className="text-xl font-bold">Phase-1 — seven reusable agent scripts</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
          Each button runs the <strong>unmodified</strong> script in <code className="font-mono">Src/starter/phase_1/</code> and shows its written output.
          <strong> Uses your real <code className="font-mono">Src/.env</code> key (server-side). No offline mock.</strong>
        </p>
      </div>
      {scripts.map((s) => <ScriptCard key={s.id} meta={s} />)}
      {scripts.length === 0 ? <p className="text-sm text-slate-500">Loading scripts…</p> : null}
    </section>
  );
}

function ScriptCard({ meta }: { meta: ScriptMeta }) {
  const [result, setResult] = useState<RunResult | null>(null);
  const [source, setSource] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true); setError(null);
    try { setResult(await api.runScript(meta.id)); }
    catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  async function viewSource() {
    try { setSource((await api.scriptSource(meta.id)).source); } catch (e) { setError(String(e)); }
  }

  return (
    <article className="card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-semibold">{meta.title}</h3>
          <p className="text-xs text-slate-500 dark:text-slate-400"><code className="font-mono">{meta.agent}.{meta.method}</code> · <code className="font-mono">Src/starter/phase_1/{meta.file}</code>{meta.exists ? "" : " · (missing)"}</p>
        </div>
        <Badge tone="indigo">Phase 1</Badge>
      </div>

      <p className="mt-2 text-sm text-slate-700 dark:text-slate-300">{meta.what_it_tests}</p>
      {meta.proves ? <p className="mt-1 text-xs text-slate-500 dark:text-slate-400"><strong>What you should see:</strong> {meta.proves}</p> : null}

      <div className="mt-3 space-y-2">
        <div className="text-xs"><span className="font-semibold">Underlying API call:</span> <code className="font-mono">{meta.underlying_api_call}</code></div>
        <div className="text-xs"><span className="font-semibold">Knowledge source:</span> {meta.knowledge_source}</div>
        <div className="text-xs"><span className="font-semibold">Run as-is:</span> <code className="font-mono">{meta.sample_command}</code></div>
        {meta.example_prompt ? <div className="text-xs"><span className="font-semibold">Example in script:</span> {meta.example_prompt}</div> : null}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <button className="btn-primary" disabled={busy} onClick={() => run()}>{busy ? "Running…" : "Run (real API)"}</button>
        <button className="btn-secondary" disabled={busy} onClick={viewSource}>View source</button>
      </div>

      {error ? <div role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{error}</div> : null}
      {result ? <OutputPane result={result} /> : null}
      {source ? <div className="mt-4"><h4 className="text-sm font-semibold">Read-only source: {meta.file}</h4><Code>{source}</Code></div> : null}
    </article>
  );
}

function Phase2({ meta, config }: { meta: ScriptMeta | null; config: AppConfig | null }) {
  const [prompt, setPrompt] = useState("");
  const [result, setResult] = useState<RunResult | null>(null);
  const [spec, setSpec] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => { api.phase2DefaultPrompt().then((d) => setPrompt(d.default_workflow_prompt)).catch(() => {}); }, []);

  async function run() {
    setBusy(true); setError(null);
    try { setResult(await api.runPhase2(prompt.trim() || null)); }
    catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }
  async function viewSpec() { try { setSpec((await api.phase2Spec()).text); } catch (e) { setError(String(e)); } }

  return (
    <section className="space-y-4">
      <div className="card p-5">
        <h2 className="text-xl font-bold">Phase-2 — Agentic Workflow (Email Router)</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
          Runs the <strong>unmodified</strong> <code className="font-mono">Src/starter/phase_2/agentic_workflow.py</code>.
          Plan → route → generate → evaluate → assemble. Reuses your Phase-1 agents. Grounded in read-only <code className="font-mono">Product-Spec-Email-Router.txt</code>.
        </p>
        {meta ? <p className="mt-1 text-xs text-slate-500"><code className="font-mono">{meta.sample_command}</code></p> : null}
        <p className="mt-2 text-xs text-slate-500"><strong>Default prompt:</strong> {config?.default_workflow_prompt}</p>
      </div>

      <div className="card p-5">
        <label htmlFor="wf" className="text-sm font-semibold">Workflow prompt (<code className="font-mono">--workflow-prompt</code>)</label>
        <textarea id="wf" value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={4}
          className="mt-2 w-full rounded-lg border border-slate-300 bg-white p-3 font-mono text-sm dark:border-slate-700 dark:bg-slate-950" />
        <p className="mt-1 text-xs text-slate-500">Leave as default, or try “Define only the key product features for the Email Router.”</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <button className="btn-primary" disabled={busy} onClick={() => run()}>{busy ? "Running…" : "Run Phase-2 (real API)"}</button>
          <button className="btn-secondary" onClick={() => setPrompt(config?.default_workflow_prompt ?? "")}>Reset to default</button>
          <button className="btn-secondary" onClick={viewSpec}>View product spec</button>
        </div>
      </div>

      {error ? <div role="alert" className="card border-rose-300 bg-rose-50 p-4 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{error}</div> : null}
      {result ? <div className="card p-5"><OutputPane result={result} /></div> : null}
      {spec ? <div className="card p-5"><h3 className="text-sm font-semibold">Read-only Product-Spec-Email-Router.txt</h3><Code>{spec}</Code></div> : null}
    </section>
  );
}

function Outputs() {
  const [files, setFiles] = useState<OutputFile[]>([]);
  const [dir, setDir] = useState("");
  const [view, setView] = useState<{ name: string; text: string } | null>(null);
  const reload = () => api.outputs().then((o) => { setFiles(o.outputs); setDir(o.outputs_dir); }).catch(() => {});
  useEffect(() => { reload(); }, []);
  return (
    <section className="space-y-4">
      <div className="card p-5">
        <h2 className="text-xl font-bold">Saved written output files</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">Every run writes captured output to a WebUI-local file (never inside <code className="font-mono">Src</code>).</p>
        <p className="mt-1 text-xs text-slate-500"><code className="font-mono break-all">{dir}</code></p>
        <button className="btn-secondary mt-3" onClick={reload}>Refresh</button>
      </div>
      {files.length === 0 ? <p className="text-sm text-slate-500">No saved outputs yet. Run a script first.</p> : (
        <ul className="space-y-2">
          {files.map((f) => (
            <li key={f.name} className="card flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
              <code className="font-mono">{f.name}</code>
              <span className="text-xs text-slate-500">{f.size} bytes · {f.modified_utc}</span>
              <button className="btn-secondary" onClick={async () => setView({ name: f.name, text: await api.outputText(f.name) })}>Open</button>
            </li>
          ))}
        </ul>
      )}
      {view ? <div className="card p-5"><h3 className="text-sm font-semibold">{view.name}</h3><Code>{view.text}</Code></div> : null}
    </section>
  );
}

function Assignment() {
  const [docs, setDocs] = useState<AssignmentDoc[]>([]);
  const [sel, setSel] = useState<string | null>(null);
  useEffect(() => { api.assignment().then((a) => { setDocs(a.documents); if (a.documents.length) setSel(a.documents[0].id); }).catch(() => {}); }, []);
  const current = docs.find((d) => d.id === sel) ?? null;
  const groups = Array.from(new Set(docs.map((d) => d.group)));
  return (
    <section className="grid gap-4 md:grid-cols-[260px_1fr]">
      <aside className="card max-h-[70vh] overflow-y-auto p-3">
        {groups.map((g) => (
          <div key={g} className="mb-3">
            <h3 className="px-2 text-xs font-bold uppercase tracking-wide text-slate-500">{g}</h3>
            <ul className="mt-1 space-y-1">
              {docs.filter((d) => d.group === g).map((d) => (
                <li key={d.id}>
                  <button onClick={() => setSel(d.id)} className={`w-full rounded px-2 py-1 text-left text-sm ${sel === d.id ? "bg-brand-600 text-white" : "hover:bg-slate-100 dark:hover:bg-slate-800"}`}>{d.title}</button>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </aside>
      <div className="card p-5">
        <h2 className="text-xl font-bold">Assignment & documentation</h2>
        <p className="mt-1 text-xs text-slate-500">Read-only, from <code className="font-mono">Src/README.md</code>, <code className="font-mono">starter/reflection.md</code>, <code className="font-mono">Product-Spec-Email-Router.txt</code>, etc. University-assignment framing.</p>
        {current ? (<><h3 className="mt-3 text-lg font-semibold">{current.title}</h3><Code>{current.content}</Code></>) : <p className="mt-3 text-sm text-slate-500">Loading…</p>}
      </div>
    </section>
  );
}

function Source() {
  const [path, setPath] = useState("starter/phase_1/workflow_agents/base_agents.py");
  const [source, setSource] = useState("");
  const [error, setError] = useState<string | null>(null);
  async function load(p = path) { setError(null); try { setSource((await api.source(p)).source); } catch (e) { setError(String(e)); } }
  useEffect(() => { load(); }, []);
  const quick = [
    "starter/phase_1/workflow_agents/base_agents.py",
    "starter/phase_2/agentic_workflow.py",
    "starter/phase_2/workflow_agents/base_agents.py",
    "starter/phase_1/direct_prompt_agent.py",
    "starter/phase_1/augmented_prompt_agent.py",
    "starter/phase_1/knowledge_augmented_prompt_agent.py",
    "starter/phase_1/rag_knowledge_prompt_agent.py",
    "starter/phase_1/evaluation_agent.py",
    "starter/phase_1/routing_agent.py",
    "starter/phase_1/action_planning_agent.py",
    "starter/phase_2/Product-Spec-Email-Router.txt",
  ];
  return (
    <section className="space-y-4">
      <div className="card p-5">
        <h2 className="text-xl font-bold">Read-only source viewer</h2>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">View your unmodified code. <code className="font-mono">.env</code> and secrets are never served.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <input value={path} onChange={(e) => setPath(e.target.value)} className="min-w-[280px] flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 font-mono text-sm dark:border-slate-700 dark:bg-slate-950" />
          <button className="btn-primary" onClick={() => load()}>Open</button>
        </div>
        <div className="mt-2 flex flex-wrap gap-1">
          {quick.map((q) => <button key={q} className="btn-secondary text-xs" onClick={() => { setPath(q); load(q); }}>{q.split("/").pop()}</button>)}
        </div>
      </div>
      {error ? <div role="alert" className="card border-rose-300 bg-rose-50 p-4 text-sm text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">{error}</div> : null}
      <div className="card p-5"><Code>{source}</Code></div>
    </section>
  );
}

function Architecture({ config }: { config: AppConfig | null }) {
  return (
    <section className="space-y-4">
      <div className="card p-5">
        <h2 className="text-xl font-bold">Architecture — WebUI reuses Src without modifying it</h2>
        <Code>{ARCHITECTURE}</Code>
      </div>
      <div className="card p-5">
        <h3 className="font-semibold">Why your Src still works and stays unchanged</h3>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm text-slate-700 dark:text-slate-300">
          <li>Scripts run <strong>as-is, unmodified</strong>; we only read them.</li>
          <li><code className="font-mono">PYTHONDONTWRITEBYTECODE=1</code> → no new <code className="font-mono">__pycache__</code> in Src.</li>
          <li>Subprocess <code className="font-mono">cwd</code> is a WebUI scratch dir; outputs are written under <code className="font-mono">WebUI/.runtime/outputs</code>, never Src.</li>
          <li>RAG already writes temp CSVs to a <code className="font-mono">tempfile.TemporaryDirectory</code> outside Src; Phase-2 writes nothing.</li>
          <li>We never create/edit <code className="font-mono">Src/.env</code>; we read it; key is never sent to the browser or logged.</li>
          <li>Checksums of Src are compared before/after; Src's own unmodified tests still pass.</li>
        </ul>
        <p className="mt-2 text-xs text-slate-500">Src root: <code className="font-mono break-all">{config?.src_root}</code></p>
      </div>
      <div className="card p-5">
        <h3 className="font-semibold">Original Phase-2 diagram (from Src README, read-only)</h3>
        <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">See the <strong>Assignment</strong> tab → Src README for the original C4 model and mermaid flows.</p>
      </div>
    </section>
  );
}
