import { useState, useRef, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { uploadPDF, createProgressStream } from "../api/client";
import ProgressBar from "../components/ProgressBar";
import type { ProgressEvent } from "../types";

const PIPELINE_STEPS = [
  "Extracting tables",
  "Filtering data",
  "Normalising via LLM",
  "Loading transactions",
  "Generating embeddings",
];

type UploadState = "idle" | "uploading" | "processing" | "done" | "error";

export default function UploadPage() {
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadState, setUploadState] = useState<UploadState>("idle");
  const [progress, setProgress] = useState<ProgressEvent | null>(null);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const fileInputRef = useRef<HTMLInputElement>(null);
  const esRef = useRef<EventSource | null>(null);
  const navigate = useNavigate();

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const dropped = e.dataTransfer.files[0];
    if (dropped?.type === "application/pdf") setFile(dropped);
    else setErrorMsg("Only PDF files are accepted.");
  }, []);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const selected = e.target.files?.[0];
    if (selected) setFile(selected);
  };

  const handleUpload = async () => {
    if (!file) return;
    setErrorMsg("");
    setUploadState("uploading");

    try {
      const { job_id } = await uploadPDF(file);
      setUploadState("processing");

      const es = createProgressStream(job_id);
      esRef.current = es;

      es.onmessage = (e: MessageEvent) => {
        const data: ProgressEvent = JSON.parse(e.data);
        setProgress(data);

        if (data.status === "complete") {
          setUploadState("done");
          es.close();
        }
        if (data.status === "error") {
          setUploadState("error");
          setErrorMsg("Pipeline failed. Check server logs.");
          es.close();
        }
      };

      es.onerror = () => {
        setUploadState("error");
        setErrorMsg("Lost connection to server during processing.");
        es.close();
      };
    } catch (err: unknown) {
      setUploadState("error");
      setErrorMsg(err instanceof Error ? err.message : "Upload failed.");
    }
  };

  const reset = () => {
    esRef.current?.close();
    setFile(null);
    setProgress(null);
    setUploadState("idle");
    setErrorMsg("");
  };

  return (
    <div className="page upload-page">
      <header className="page-header">
        <div className="logo-mark">⬡</div>
        <h1>Finance<span className="accent">Agent</span></h1>
        <p className="subtitle">Upload a bank statement PDF to begin</p>
      </header>

      <main className="upload-main">
        {/* Drop zone */}
        {uploadState === "idle" && (
          <div
            className={`drop-zone ${isDragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf"
              onChange={handleFileChange}
              style={{ display: "none" }}
            />
            {file ? (
              <div className="file-selected">
                <div className="file-icon">📄</div>
                <div>
                  <p className="file-name">{file.name}</p>
                  <p className="file-size">{(file.size / 1024).toFixed(1)} KB</p>
                </div>
              </div>
            ) : (
              <div className="drop-prompt">
                <div className="drop-icon">↑</div>
                <p>Drop your PDF here or <span className="link-text">browse</span></p>
                <p className="drop-hint">Bank statements, credit card exports</p>
              </div>
            )}
          </div>
        )}

        {/* Error message */}
        {errorMsg && <p className="error-msg">⚠ {errorMsg}</p>}

        {/* Action buttons */}
        {uploadState === "idle" && file && (
          <button className="btn-primary" onClick={handleUpload}>
            Process Statement
          </button>
        )}

        {/* Progress section */}
        {(uploadState === "uploading" || uploadState === "processing") && (
          <div className="processing-section">
            <p className="processing-label">
              {uploadState === "uploading" ? "Uploading…" : "Running pipeline"}
            </p>
            <ProgressBar progress={progress} steps={PIPELINE_STEPS} />
          </div>
        )}

        {/* Done state */}
        {uploadState === "done" && (
          <div className="done-section">
            <ProgressBar progress={progress} steps={PIPELINE_STEPS} />
            <div className="done-actions">
              <button className="btn-primary" onClick={() => navigate("/chat")}>
                Go to Chat →
              </button>
              <button className="btn-ghost" onClick={reset}>
                Upload another
              </button>
            </div>
          </div>
        )}

        {/* Error state retry */}
        {uploadState === "error" && (
          <button className="btn-ghost" onClick={reset}>Retry</button>
        )}
      </main>
    </div>
  );
}