// Typed client for the local WebUI backend. No secrets are ever sent/received.
const API_BASE: string =
  (import.meta as any).env?.VITE_API_BASE ?? "http://127.0.0.1:8000";

export interface ScriptMeta {
  id: string;
  file: string;
  agent: string;
  method: string;
  title: string;
  what_it_tests: string;
  underlying_api_call: string;
  knowledge_source: string;
  sample_command: string;
  example_prompt?: string;
  proves?: string;
  phase: number;
  path: string;
  exists: boolean;
}

export interface ScriptsResponse {
  phase1: ScriptMeta[];
  phase2: ScriptMeta;
  srct_readonly: boolean;
}

export interface RunResult {
  id: string;
  title: string;
  agent?: string;
  method?: string;
  phase: number;
  what_it_tests?: string;
  underlying_api_call?: string;
  script: string;
  returncode: number;
  ok: boolean;
  stdout: string;
  stderr: string;
  output: string;
  duration_seconds: number;
    command: string;
  output_file: string;
  output_file_name: string;
  srct_readonly: boolean;
  not_production_remark: string;
  workflow_prompt?: string;
  sections?: {
    consolidated_plan: string;
    user_stories: string;
    product_features: string;
    engineering_tasks: string;
    failure_summary: string;
  };
}

export interface AppConfig {
  has_api_key: boolean;
  key_source: string;
  base_url: string;
  chat_model: string;
  embedding_model: string;
  min_acceptance_score: number;
  evaluator_instructions: string;
      default_workflow_prompt: string;
  srct_readonly: boolean;
  src_root: string;
  phase1_dir: string;
  phase2_dir: string;
  outputs_dir: string;
  not_production_remark: string;
  runs_scripts_as_is: boolean;
}

export interface AssignmentDoc {
  id: string;
  title: string;
  group: string;
  content: string;
}

export interface OutputFile {
  name: string;
  size: number;
  modified_utc: string;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`API ${res.status} ${res.statusText}: ${text.slice(0, 300)}`);
  }
  return (await res.json()) as T;
}

export const api = {
  base: API_BASE,
  health: () => req<{ status: string }>("/api/health"),
  config: () => req<AppConfig>("/api/config"),
  notProduction: () => req<{ remark: string }>("/api/not-production"),
  scripts: () => req<ScriptsResponse>("/api/scripts"),
  runScript: (id: string) =>
    req<RunResult>(`/api/scripts/${encodeURIComponent(id)}/run`, { method: "POST" }),
  scriptSource: (id: string) =>
    req<{ id: string; path: string; source: string }>(`/api/scripts/${encodeURIComponent(id)}/source`),
  runPhase2: (workflowPrompt: string | null) =>
    req<RunResult>("/api/phase2/run", {
      method: "POST",
      body: JSON.stringify({ workflow_prompt: workflowPrompt }),
    }),
  phase2DefaultPrompt: () => req<{ default_workflow_prompt: string }>("/api/phase2/default-prompt"),
  phase2Spec: () => req<{ path: string; text: string }>("/api/phase2/spec"),
  outputs: () => req<{ outputs_dir: string; outputs: OutputFile[] }>("/api/outputs"),
  outputText: async (name: string) => {
    const res = await fetch(`${API_BASE}/api/outputs/${encodeURIComponent(name)}`);
    if (!res.ok) throw new Error(`API ${res.status}`);
    return res.text();
  },
  assignment: () => req<{ documents: AssignmentDoc[] }>("/api/assignment"),
  source: (path: string) => req<{ path: string; source: string }>(`/api/source?path=${encodeURIComponent(path)}`),
};
