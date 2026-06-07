import type { ProgressEvent } from "../types";

interface Props {
  progress: ProgressEvent | null;
  steps: string[];
}

export default function ProgressBar({ progress, steps }: Props) {
  const currentPct = progress?.percentage ?? 0;
  const currentStep = progress?.step ?? 0;

  return (
    <div className="progress-container">
      {/* Stepped indicators */}
      <div className="step-indicators">
        {steps.map((label, i) => {
          const stepNum = i + 1;
          const isDone = currentStep > stepNum;
          const isActive = currentStep === stepNum;
          return (
            <div key={i} className={`step-item ${isDone ? "done" : ""} ${isActive ? "active" : ""}`}>
              <div className="step-dot">
                {isDone ? (
                  <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                    <path d="M2 6l3 3 5-5" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
                  </svg>
                ) : (
                  <span>{stepNum}</span>
                )}
              </div>
              <span className="step-label">{label}</span>
            </div>
          );
        })}
      </div>

      {/* Bar */}
      <div className="bar-track">
        <div className="bar-fill" style={{ width: `${currentPct}%` }} />
      </div>

      {/* Status text */}
      <div className="progress-status">
        {progress?.status === "complete" ? (
          <span className="status-done">✓ Processing complete</span>
        ) : progress ? (
          <span className="status-processing">{progress.label} — {currentPct}%</span>
        ) : null}
      </div>
    </div>
  );
}