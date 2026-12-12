/**
 * Real Monebod Studio workbench API client.
 *
 * Unlike the earlier inline postWorkbench helper, this helper:
 * - Parses HTTP + JSON success flags cleanly (throwing whenever ok===false or success===false).
 * - Supports uploading browser File/DataURLs to POST /api/workbench-upload so tools receive real disk paths.
 * - Exposes resolved /preview/... and /samples/... artifact URLs back to the UI.
 */

export interface WorkbenchCallResult<TData = Record<string, unknown>> {
  ok: boolean;
  tool: string;
  success: boolean;
  data: TData;
  artifacts: string[];
  artifact_urls: string[];
  url_map: Record<string, string>;
  primary_url?: string | null;
  error?: string | null;
  cost_usd?: number;
  duration_seconds?: number;
  model?: string | null;
  job_id?: string;
}

export interface WorkbenchUploadResult {
  ok: boolean;
  project_id: string;
  path: string;
  rel_path: string;
  preview_url: string;
  bytes: number;
}

export async function uploadWorkbenchDataUrl(
  projectId: string,
  filename: string,
  dataUrl: string
): Promise<WorkbenchUploadResult> {
  const res = await fetch("/api/workbench-upload", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      project_id: projectId,
      filename,
      data_url: dataUrl,
    }),
  });
  const text = await res.text();
  let json: Partial<WorkbenchUploadResult> & { detail?: string; error?: string } = {};
  if (text) {
    try {
      json = JSON.parse(text);
    } catch {
      json = { error: text };
    }
  }
  if (!res.ok || !json.ok || !json.path) {
    throw new Error(json.detail || json.error || `Upload failed (HTTP ${res.status})`);
  }
  return json as WorkbenchUploadResult;
}

export async function uploadWorkbenchFile(
  projectId: string,
  file: File
): Promise<WorkbenchUploadResult> {
  const dataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () =>
      typeof reader.result === "string"
        ? resolve(reader.result)
        : reject(new Error("Failed to read file as DataURL"));
    reader.onerror = () => reject(new Error("File read failed"));
    reader.readAsDataURL(file);
  });
  return uploadWorkbenchDataUrl(projectId, file.name, dataUrl);
}

export async function runWorkbenchTool<TData = Record<string, unknown>>(
  toolName: string,
  projectId: string,
  inputs: Record<string, unknown>,
  options?: {
    humanElected?: boolean;
    electionId?: string;
    signal?: AbortSignal;
  }
): Promise<WorkbenchCallResult<TData>> {
  const res = await fetch(`/api/workbench/${encodeURIComponent(toolName)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      project_id: projectId,
      human_elected: options?.humanElected ?? false,
      election_id: options?.electionId,
      inputs,
    }),
    signal: options?.signal,
  });

  const text = await res.text();
  let json: Partial<WorkbenchCallResult<TData>> & { detail?: string; error?: string } = {};
  if (text) {
    try {
      json = JSON.parse(text);
    } catch {
      json = { error: text };
    }
  }

  if (!res.ok) {
    throw new Error(json.detail || json.error || `HTTP ${res.status}`);
  }
  if (json.ok === false || json.success === false) {
    throw new Error(json.error || json.detail || `${toolName} failed`);
  }
  return json as WorkbenchCallResult<TData>;
}
