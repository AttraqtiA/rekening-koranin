export type JobStatus = "queued" | "processing" | "completed" | "failed";

export type Job = {
  id: string;
  original_filename: string;
  status: JobStatus;
  page_count: number;
  row_count: number;
  error_message: string | null;
  created_at: string;
  updated_at: string;
};

export type CreatedJob = {
  id: string;
  status: JobStatus;
};

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export function downloadUrl(jobId: string, format: "csv" | "xlsx") {
  return `${apiBaseUrl}/api/jobs/${jobId}/download?format=${format}`;
}

export async function uploadStatement(files: File[]): Promise<CreatedJob> {
  const body = new FormData();
  files.forEach((file) => {
    body.append("files", file);
  });

  const response = await fetch(`${apiBaseUrl}/api/jobs`, {
    method: "POST",
    body,
  });

  if (!response.ok) {
    throw new Error(await readApiError(response));
  }

  return response.json();
}

export async function getJob(jobId: string): Promise<Job> {
  const response = await fetch(`${apiBaseUrl}/api/jobs/${jobId}`, {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await readApiError(response));
  }

  return response.json();
}

async function readApiError(response: Response): Promise<string> {
  try {
    const payload = await response.json();
    return payload.detail ?? "Request failed.";
  } catch {
    return "Request failed.";
  }
}

