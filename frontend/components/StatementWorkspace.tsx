"use client";

import { ChangeEvent, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, Loader2, UploadCloud, XCircle } from "lucide-react";

import { downloadUrl, getJob, Job, uploadStatement } from "@/lib/api";

const statusLabels: Record<Job["status"], string> = {
  queued: "Queued",
  processing: "Processing",
  completed: "Ready",
  failed: "Failed",
};

export function StatementWorkspace() {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = selectedFile !== null && !busy;
  const activeJob = job && (job.status === "queued" || job.status === "processing");

  useEffect(() => {
    if (!activeJob) {
      return;
    }

    const timer = window.setInterval(async () => {
      try {
        const nextJob = await getJob(job.id);
        setJob(nextJob);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unable to refresh job.");
      }
    }, 2500);

    return () => window.clearInterval(timer);
  }, [activeJob, job?.id]);

  const statusIcon = useMemo(() => {
    if (!job) {
      return <FileSpreadsheet aria-hidden="true" />;
    }
    if (job.status === "completed") {
      return <CheckCircle2 aria-hidden="true" />;
    }
    if (job.status === "failed") {
      return <XCircle aria-hidden="true" />;
    }
    return <Loader2 aria-hidden="true" className="spin" />;
  }, [job]);

  async function submit() {
    if (!selectedFile) {
      return;
    }

    setBusy(true);
    setError(null);
    setJob(null);

    try {
      const created = await uploadStatement(selectedFile);
      const nextJob = await getJob(created.id);
      setJob(nextJob);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    setSelectedFile(event.target.files?.[0] ?? null);
    setError(null);
  }

  return (
    <main className="workspace">
      <section className="topbar">
        <div>
          <p className="eyebrow">Rekening Koranin</p>
          <h1>Statement extraction</h1>
        </div>
        <div className="privacy">Local OCR</div>
      </section>

      <section className="work-grid">
        <div className="upload-zone">
          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,image/jpeg,image/png"
            onChange={onFileChange}
            className="sr-only"
          />
          <button className="drop-target" type="button" onClick={() => inputRef.current?.click()}>
            <UploadCloud aria-hidden="true" />
            <span>{selectedFile ? selectedFile.name : "Choose statement"}</span>
          </button>
          <div className="upload-actions">
            <button className="primary" type="button" disabled={!canSubmit} onClick={submit}>
              {busy ? <Loader2 aria-hidden="true" className="spin" /> : <UploadCloud aria-hidden="true" />}
              <span>Process</span>
            </button>
          </div>
        </div>

        <div className={`status-panel ${job?.status ?? "idle"}`}>
          <div className="status-heading">
            <div className="status-icon">{statusIcon}</div>
            <div>
              <p className="label">Status</p>
              <h2>{job ? statusLabels[job.status] : "Waiting"}</h2>
            </div>
          </div>

          <dl className="metrics">
            <div>
              <dt>Pages</dt>
              <dd>{job?.page_count ?? "-"}</dd>
            </div>
            <div>
              <dt>Rows</dt>
              <dd>{job?.row_count ?? "-"}</dd>
            </div>
          </dl>

          {job?.status === "completed" && (
            <div className="download-row">
              <a className="download" href={downloadUrl(job.id, "csv")}>
                <Download aria-hidden="true" />
                <span>CSV</span>
              </a>
              <a className="download" href={downloadUrl(job.id, "xlsx")}>
                <Download aria-hidden="true" />
                <span>XLSX</span>
              </a>
            </div>
          )}

          {job?.status === "failed" && <p className="error">{job.error_message ?? "Processing failed."}</p>}
          {error && <p className="error">{error}</p>}
        </div>
      </section>
    </main>
  );
}

