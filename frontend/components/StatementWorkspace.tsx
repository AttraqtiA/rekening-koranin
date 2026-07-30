"use client";

import {
  ChangeEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  CheckCircle2,
  ChevronDown,
  Download,
  FileSpreadsheet,
  FileText,
  FolderOpen,
  Globe,
  Loader2,
  Moon,
  Play,
  Sun,
  Upload,
  XCircle,
} from "lucide-react";

import { downloadUrl, getJob, Job, uploadStatement } from "@/lib/api";

/* ─── i18n ─── */

const translations = {
  en: {
    welcome_title: "Welcome",
    welcome_subtitle:
      "Customize your experience before you begin.",
    language: "Language",
    theme: "Theme",
    theme_dark: "Dark",
    theme_light: "Light",
    continue: "Get Started",
    hero_badge: "Universitas Ciputra — Informatics",
    hero_title: "Rekening Koranin",
    hero_subtitle:
      "Transform Indonesian bank statements into structured spreadsheets. Powered by a custom YOLOv12 + PaddleOCR pipeline — all processing done locally.",
    hero_cta: "Start Extracting",
    pipeline_label: "How It Works",
    pipeline_title: "AI-Powered Extraction Pipeline",
    pipeline_subtitle:
      "A four-stage deep learning pipeline that detects, analyzes, and digitizes your bank statement data with high precision.",
    step1_title: "Upload",
    step1_desc:
      "Upload your bank statement as PDF, JPG, or PNG. Multi-page PDFs are automatically split into individual page images at 250 DPI.",
    step1_tech: "PDF2Image · PIL",
    step2_title: "Table Detection",
    step2_desc:
      "A fine-tuned YOLOv12 model (Stage 1) scans each page and detects the exact bounding box of the transaction table, isolating it from headers, footers, and logos.",
    step2_tech: "YOLOv12 · Stage 1",
    step3_title: "Structure Recognition",
    step3_desc:
      "A second YOLOv12 model (Stage 2) analyzes the cropped table to detect both row and column boundaries, accurately reconstructing the grid structure.",
    step3_tech: "YOLOv12 · Stage 2",
    step4_title: "OCR & Export",
    step4_desc:
      "PaddleOCR reads every text fragment in the table. Each fragment is mapped to its row and column, producing a clean structured table exported as CSV and XLSX.",
    step4_tech: "PaddleOCR · Pandas",
    workspace_label: "Extract",
    workspace_title: "Upload Your Statement",
    select_files: "Select Files",
    select_folder: "Select Folder",
    download_sample: "Download Sample",
    files_ready: "file(s) ready for processing",
    start_extraction: "Start Extraction",
    status: "Status",
    status_waiting: "Waiting",
    status_queued: "Queued",
    status_processing: "Processing",
    status_ready: "Ready",
    status_failed: "Failed",
    pages: "Pages",
    rows: "Rows",
    footer_developed: "Developed by",
    footer_student_id: "Student ID",
    footer_university: "Universitas Ciputra",
    nav_local: "Local OCR",
  },
  id: {
    welcome_title: "Selamat Datang",
    welcome_subtitle:
      "Sesuaikan pengalaman Anda sebelum memulai.",
    language: "Bahasa",
    theme: "Tema",
    theme_dark: "Gelap",
    theme_light: "Terang",
    continue: "Mulai",
    hero_badge: "Universitas Ciputra — Informatika",
    hero_title: "Rekening Koranin",
    hero_subtitle:
      "Ubah rekening koran bank Indonesia menjadi spreadsheet terstruktur. Didukung oleh pipeline YOLOv12 + PaddleOCR kustom — semua pemrosesan dilakukan secara lokal.",
    hero_cta: "Mulai Ekstraksi",
    pipeline_label: "Cara Kerja",
    pipeline_title: "Pipeline Ekstraksi Berbasis AI",
    pipeline_subtitle:
      "Pipeline deep learning empat tahap yang mendeteksi, menganalisis, dan mendigitasi data rekening koran Anda dengan presisi tinggi.",
    step1_title: "Unggah",
    step1_desc:
      "Unggah rekening koran Anda dalam format PDF, JPG, atau PNG. PDF multi-halaman otomatis dipisah menjadi gambar halaman individual pada 250 DPI.",
    step1_tech: "PDF2Image · PIL",
    step2_title: "Deteksi Tabel",
    step2_desc:
      "Model YOLOv12 yang telah di-fine-tune (Stage 1) memindai setiap halaman dan mendeteksi bounding box yang tepat dari tabel transaksi, memisahkannya dari header, footer, dan logo.",
    step2_tech: "YOLOv12 · Stage 1",
    step3_title: "Pengenalan Struktur",
    step3_desc:
      "Model YOLOv12 kedua (Stage 2) menganalisis tabel yang dipotong untuk mendeteksi batas baris dan kolom, secara akurat merekonstruksi struktur grid.",
    step3_tech: "YOLOv12 · Stage 2",
    step4_title: "OCR & Ekspor",
    step4_desc:
      "PaddleOCR membaca setiap fragmen teks dalam tabel. Setiap fragmen dipetakan ke baris dan kolomnya, menghasilkan tabel terstruktur yang diekspor sebagai CSV dan XLSX.",
    step4_tech: "PaddleOCR · Pandas",
    workspace_label: "Ekstraksi",
    workspace_title: "Unggah Rekening Koran Anda",
    select_files: "Pilih File",
    select_folder: "Pilih Folder",
    download_sample: "Unduh Contoh",
    files_ready: "file siap diproses",
    start_extraction: "Mulai Ekstraksi",
    status: "Status",
    status_waiting: "Menunggu",
    status_queued: "Antrian",
    status_processing: "Memproses",
    status_ready: "Selesai",
    status_failed: "Gagal",
    pages: "Halaman",
    rows: "Baris",
    footer_developed: "Dikembangkan oleh",
    footer_student_id: "Angkatan",
    footer_university: "Universitas Ciputra",
    nav_local: "OCR Lokal",
  },
} as const;

type Lang = keyof typeof translations;

/* ─── Component ─── */

export function StatementWorkspace() {
  /* Preferences */
  const [showWelcome, setShowWelcome] = useState(true);
  const [lang, setLang] = useState<Lang>("en");
  const [theme, setTheme] = useState<"dark" | "light">("dark");

  const t = translations[lang];

  /* Upload state */
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canSubmit = selectedFiles.length > 0 && !busy;
  const activeJob =
    job && (job.status === "queued" || job.status === "processing");

  /* Apply theme */
  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);

  /* IntersectionObserver fallback for pipeline steps */
  useEffect(() => {
    if (typeof CSS !== "undefined" && CSS.supports?.("animation-timeline: view()")) {
      return; /* CSS handles it */
    }
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");
          }
        });
      },
      { threshold: 0.15 }
    );

    document.querySelectorAll(".pipeline-step").forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [showWelcome]);

  /* Poll job */
  useEffect(() => {
    if (!activeJob) return;

    const timer = window.setInterval(async () => {
      try {
        const nextJob = await getJob(job.id);
        setJob(nextJob);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Unable to refresh job."
        );
      }
    }, 2500);

    return () => window.clearInterval(timer);
  }, [activeJob, job?.id]);

  /* Status */
  const statusLabels: Record<Job["status"], string> = {
    queued: t.status_queued,
    processing: t.status_processing,
    completed: t.status_ready,
    failed: t.status_failed,
  };

  const statusIcon = useMemo(() => {
    if (!job) return <FileSpreadsheet aria-hidden="true" />;
    if (job.status === "completed")
      return <CheckCircle2 aria-hidden="true" />;
    if (job.status === "failed") return <XCircle aria-hidden="true" />;
    return <Loader2 aria-hidden="true" className="spin" />;
  }, [job]);

  /* Handlers */
  async function submit() {
    if (selectedFiles.length === 0) return;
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
    if (event.target.files && event.target.files.length > 0) {
      const allFiles = Array.from(event.target.files);
      const validFiles = allFiles.filter(f => 
        f.type === "application/pdf" || f.type === "image/jpeg" || f.type === "image/png"
      );
      
      setSelectedFiles(validFiles);
      if (validFiles.length === 0) {
        setError("Upload a PDF, JPG, or PNG bank statement.");
      } else {
        setError(null);
      }
    } else {
      setSelectedFiles([]);
      setError(null);
    }
  }

  const scrollToWorkspace = useCallback(() => {
    document
      .getElementById("workspace")
      ?.scrollIntoView({ behavior: "smooth" });
  }, []);

  /* ═══════════════════════════════════════════════
     RENDER
     ═══════════════════════════════════════════════ */

  return (
    <>
      {/* ── Welcome Modal ── */}
      {showWelcome && (
        <div className="welcome-overlay">
          <div className="welcome-card">
            <img
              src="/uc_logo.png"
              alt="UC Logo"
              className="welcome-logo"
            />
            <h2>{t.welcome_title}</h2>
            <p>{t.welcome_subtitle}</p>

            <div className="welcome-options">
              <div className="welcome-option-group">
                <label>{t.language}</label>
                <div className="toggle-row">
                  <button
                    type="button"
                    className={`toggle-btn ${lang === "en" ? "active" : ""}`}
                    onClick={() => setLang("en")}
                  >
                    🇬🇧 English
                  </button>
                  <button
                    type="button"
                    className={`toggle-btn ${lang === "id" ? "active" : ""}`}
                    onClick={() => setLang("id")}
                  >
                    🇮🇩 Indonesia
                  </button>
                </div>
              </div>

              <div className="welcome-option-group">
                <label>{t.theme}</label>
                <div className="toggle-row">
                  <button
                    type="button"
                    className={`toggle-btn ${theme === "dark" ? "active" : ""}`}
                    onClick={() => setTheme("dark")}
                  >
                    <Moon size={14} /> {t.theme_dark}
                  </button>
                  <button
                    type="button"
                    className={`toggle-btn ${theme === "light" ? "active" : ""}`}
                    onClick={() => setTheme("light")}
                  >
                    <Sun size={14} /> {t.theme_light}
                  </button>
                </div>
              </div>
            </div>

            <button
              type="button"
              className="welcome-continue"
              onClick={() => setShowWelcome(false)}
            >
              {t.continue} →
            </button>
          </div>
        </div>
      )}

      {/* ── Navbar ── */}
      <nav className="navbar">
        <div className="navbar-brand">
          <img src="/uc_logo.png" alt="UC" />
          <span>Rekening Koranin</span>
        </div>

        <div className="navbar-controls">
          <button
            type="button"
            className="nav-pill"
            onClick={() => setLang(lang === "en" ? "id" : "en")}
            title="Toggle Language"
          >
            <Globe size={14} />
            {lang === "en" ? "EN" : "ID"}
          </button>
          <button
            type="button"
            className="nav-toggle"
            onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
            title="Toggle Theme"
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
          </button>
          <span className="nav-pill">{t.nav_local}</span>
        </div>
      </nav>

      {/* ── Hero ── */}
      <section className="hero">
        <div className="hero-shape" aria-hidden="true" />
        <div className="hero-shape" aria-hidden="true" />
        <div className="hero-shape" aria-hidden="true" />

        <div className="hero-badge">
          <img src="/uc_logo.png" alt="" />
          {t.hero_badge}
        </div>

        <h1>{t.hero_title}</h1>
        <p className="hero-subtitle">{t.hero_subtitle}</p>

        <button type="button" className="hero-cta" onClick={scrollToWorkspace}>
          <Upload size={18} />
          {t.hero_cta}
        </button>

        <div className="scroll-hint" aria-hidden="true">
          <ChevronDown />
        </div>
      </section>

      {/* ── Pipeline Story ── */}
      <section className="pipeline-section" id="pipeline">
        <p className="section-label">{t.pipeline_label}</p>
        <h2>{t.pipeline_title}</h2>
        <p>{t.pipeline_subtitle}</p>

        <div className="pipeline-steps">
          {[
            {
              num: "1",
              title: t.step1_title,
              desc: t.step1_desc,
              tech: t.step1_tech,
              img: "/pipeline_step1.jpg?v=3",
            },
            {
              num: "2",
              title: t.step2_title,
              desc: t.step2_desc,
              tech: t.step2_tech,
              img: "/pipeline_step2.jpg?v=3",
            },
            {
              num: "3",
              title: t.step3_title,
              desc: t.step3_desc,
              tech: t.step3_tech,
              img: "/pipeline_step3.jpg?v=3",
            },
            {
              num: "4",
              title: t.step4_title,
              desc: t.step4_desc,
              tech: t.step4_tech,
              img: "/pipeline_step4.jpg?v=3",
            },
          ].map((step) => (
            <div className="pipeline-step" key={step.num}>
              <div className="step-number">{step.num}</div>
              <div className="step-content">
                <h3>{step.title}</h3>
                <p>{step.desc}</p>
                <span className="step-tech">{step.tech}</span>
                {step.img && (
                  <div className="step-image-container">
                    <img src={step.img} alt={`Visualization for step ${step.num}`} />
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* ── Workspace ── */}
      <section className="workspace-section" id="workspace">
        <p className="section-label">{t.workspace_label}</p>
        <h2>{t.workspace_title}</h2>

        <div className="workspace-grid">
          {/* Upload Panel */}
          <div className="upload-panel">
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
              // @ts-expect-error React doesn't officially support webkitdirectory yet
              webkitdirectory=""
              accept="application/pdf,image/jpeg,image/png"
              onChange={onFileChange}
              className="sr-only"
            />

            <div className="upload-body">
              <div className="upload-buttons">
                <button
                  className="upload-btn"
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                >
                  <FileText aria-hidden="true" />
                  <span>{t.select_files}</span>
                </button>
                <button
                  className="upload-btn"
                  type="button"
                  onClick={() => folderInputRef.current?.click()}
                >
                  <FolderOpen aria-hidden="true" />
                  <span>{t.select_folder}</span>
                </button>
              </div>

              {selectedFiles.length > 0 && (
                <div className="file-indicator">
                  {selectedFiles.length} {t.files_ready}
                </div>
              )}
            </div>

            <div className="upload-footer">
              <a
                className="sample-link"
                href="/Test_RekeningKoranin.pdf"
                download
              >
                <Download size={14} />
                {t.download_sample}
              </a>
              <button
                className="btn-primary"
                type="button"
                disabled={!canSubmit}
                onClick={submit}
              >
                {busy ? (
                  <Loader2 aria-hidden="true" className="spin" />
                ) : (
                  <Play aria-hidden="true" />
                )}
                <span>{t.start_extraction}</span>
              </button>
            </div>
          </div>

          {/* Status Panel */}
          <div className={`status-panel ${job?.status ?? "idle"}`}>
            <div className="status-heading">
              <div className="status-icon-box">{statusIcon}</div>
              <div>
                <p className="status-label">{t.status}</p>
                <h3>{job ? statusLabels[job.status] : t.status_waiting}</h3>
              </div>
            </div>

            <dl className="metrics-grid">
              <div className="metric-card">
                <dt>{t.pages}</dt>
                <dd>{job?.page_count ?? "–"}</dd>
              </div>
              <div className="metric-card">
                <dt>{t.rows}</dt>
                <dd>{job?.row_count ?? "–"}</dd>
              </div>
            </dl>

            {job?.status === "completed" && (
              <div className="download-grid">
                <a className="btn-download" href={downloadUrl(job.id, "csv")}>
                  <Download aria-hidden="true" />
                  <span>CSV</span>
                </a>
                <a className="btn-download" href={downloadUrl(job.id, "xlsx")}>
                  <Download aria-hidden="true" />
                  <span>XLSX</span>
                </a>
              </div>
            )}

            {job?.status === "failed" && (
              <p className="error-message">
                {job.error_message ?? "Processing failed."}
              </p>
            )}
            {error && <p className="error-message">{error}</p>}
          </div>
        </div>
      </section>

      {/* ── Footer ── */}
      <footer className="site-footer">
        <p>
          {t.footer_developed}:{" "}
          <strong>Lie, Samuel Miracle Kristanto</strong>
          {" · "}
          {t.footer_student_id}: <strong>Informatics 2022</strong>
          {" · "}
          <a href="https://www.uc.ac.id" target="_blank" rel="noopener noreferrer">
            {t.footer_university}
          </a>
        </p>
      </footer>
    </>
  );
}
