"use client";

import { ChangeEvent, useEffect, useMemo, useRef, useState } from "react";
import { CheckCircle2, Download, FileSpreadsheet, Loader2, UploadCloud, XCircle, FileText, FolderOpen, Play } from "lucide-react";

import { downloadUrl, getJob, Job, uploadStatement } from "@/lib/api";

const statusLabels: Record<Job["status"], string> = {
  queued: "Queued",
  processing: "Processing",
  completed: "Ready",
  failed: "Failed",
};

export function StatementWorkspace() {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = selectedFiles.length > 0 && !busy;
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
    if (selectedFiles.length === 0) {
      return;
    }

    setBusy(true);
    setError(null);
    setJob(null);

    try {
      const created = await uploadStatement(selectedFiles);
      const nextJob = await getJob(created.id);
      setJob(nextJob);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setBusy(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    if (event.target.files) {
      setSelectedFiles(Array.from(event.target.files));
    } else {
      setSelectedFiles([]);
    }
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
            ref={fileInputRef}
            type="file"
            multiple
            accept="application/pdf,image/jpeg,image/png"
            onChange={onFileChange}
            className="sr-only"
          />
          <input
            ref={folderInputRef}
            type="file"
            multiple
            // @ts-expect-error React doesn't officially support webkitdirectory yet but browsers do
            webkitdirectory=""
            accept="application/pdf,image/jpeg,image/png"
            onChange={onFileChange}
            className="sr-only"
          />
          <div className="showcase" style={{ margin: "32px", marginBottom: "0", marginTop: "0", borderBottom: "none", borderBottomLeftRadius: 0, borderBottomRightRadius: 0 }}>
            <div className="author-tag" style={{ display: "flex", alignItems: "center", gap: "12px", justifyContent: "center" }}>
              <img src="/uc_logo.png" alt="Universitas Ciputra Logo" style={{ height: "32px", width: "auto" }} />
              <span>Developed by: Lie, Samuel Miracle Kristanto - 0706012210011</span>
            </div>
            <div className="showcase-content">
              <h2>State-of-the-Art Pipeline</h2>
              <p>
                This platform is powered by a custom YOLOv12 model for high-precision table detection and structure recognition, integrated with PaddleOCR for robust text extraction. Upload your bank statements below to instantly generate accurate, spreadsheet-ready financial data.
              </p>
            </div>
          </div>
          <div style={{ display: "flex", flexDirection: "column", height: "100%", width: "100%", padding: "32px", alignItems: "center", justifyContent: "center", gap: "24px" }}>
            <div style={{ display: "flex", gap: "20px", width: "100%" }}>
              <button className="drop-target" type="button" onClick={() => fileInputRef.current?.click()} style={{ flex: 1 }}>
                <FileText aria-hidden="true" />
                <span>Select Files</span>
              </button>
              <button className="drop-target" type="button" onClick={() => folderInputRef.current?.click()} style={{ flex: 1 }}>
                <FolderOpen aria-hidden="true" />
                <span>Select Folder</span>
              </button>
            </div>
            <div style={{ display: "flex", justifyContent: "center", width: "100%" }}>
              <a className="download" href="/Test_RekeningKoranin.pdf" download style={{ padding: "12px 24px", fontSize: "14px" }}>
                <Download aria-hidden="true" />
                <span>Download Sample Statement</span>
              </a>
            </div>
            {selectedFiles.length > 0 && (
              <div style={{ fontSize: "16px", fontWeight: "600", color: "var(--accent)" }}>
                {selectedFiles.length} file(s) ready for processing
              </div>
            )}
          </div>
          <div className="upload-actions">
            <button className="primary" type="button" disabled={!canSubmit} onClick={submit}>
              {busy ? <Loader2 aria-hidden="true" className="spin" /> : <Play aria-hidden="true" />}
              <span>Start Extraction</span>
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

