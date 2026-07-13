"use client";

import { Download, FileJson, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import {
  createDatasetExport,
  getDatasetExportFileUrl,
  getLatestDatasetExport,
} from "@/lib/api";
import type { DatasetExport, ExportPreviewRecord } from "@/types/episodes";

type SplitFilter = "all" | "train" | "validation" | "test";

const SPLIT_FILTERS: SplitFilter[] = ["all", "train", "validation", "test"];

export function ExportsClient() {
  const [datasetExport, setDatasetExport] = useState<DatasetExport | null>(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [activeSplit, setActiveSplit] = useState<SplitFilter>("all");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const previewRecords = useMemo(() => {
    if (!datasetExport) {
      return [];
    }
    if (activeSplit === "all") {
      return datasetExport.preview;
    }
    return datasetExport.preview.filter((record) => record.split === activeSplit);
  }, [activeSplit, datasetExport]);

  async function loadLatestExport() {
    setLoading(true);
    setError(null);
    try {
      setDatasetExport(await getLatestDatasetExport());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load export");
    } finally {
      setLoading(false);
    }
  }

  async function handleCreateExport() {
    setExporting(true);
    setError(null);
    setMessage(null);
    try {
      const result = await createDatasetExport();
      setDatasetExport(result);
      setMessage(`Exported ${result.total_count} reviewed chunks`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Dataset export failed");
    } finally {
      setExporting(false);
    }
  }

  useEffect(() => {
    void loadLatestExport();
  }, []);

  return (
    <>
      <div className="page-heading">
        <div>
          <h1 className="page-title">Exports</h1>
          <p className="page-subtitle">
            {datasetExport
              ? `${datasetExport.total_count} records / ${formatDuration(
                  datasetExport.total_duration_seconds,
                )}`
              : "Reviewed chunk dataset"}
          </p>
        </div>
        <div className="heading-actions">
          <button
            className="button secondary icon-button"
            type="button"
            onClick={loadLatestExport}
            disabled={loading || exporting}
            title="Refresh export"
          >
            <RefreshCw size={16} aria-hidden="true" />
          </button>
          <button
            className="button"
            type="button"
            onClick={handleCreateExport}
            disabled={exporting}
            title="Create dataset export"
          >
            <FileJson size={16} aria-hidden="true" />
            {exporting ? "Exporting" : "Export"}
          </button>
        </div>
      </div>

      <section className="panel">
        {message ? <div className="notice">{message}</div> : null}
        {error ? <div className="notice error">{error}</div> : null}
        {datasetExport ? (
          <>
            <div className="export-summary-grid">
              <SummaryCell
                label="Generated"
                value={formatDateTime(datasetExport.generated_at)}
              />
              <SummaryCell label="Export ID" value={datasetExport.export_id} />
              <SummaryCell
                label="Records"
                value={datasetExport.total_count.toLocaleString()}
              />
              <SummaryCell
                label="Duration"
                value={formatDuration(datasetExport.total_duration_seconds)}
              />
              <SummaryCell label="Output" value={datasetExport.output_dir} />
            </div>
            <div className="table-wrap compact">
              <table className="episode-table export-table">
                <thead>
                  <tr>
                    <th>Split</th>
                    <th>Records</th>
                    <th>Duration</th>
                    <th>Path</th>
                    <th>File</th>
                  </tr>
                </thead>
                <tbody>
                  {datasetExport.splits.map((split) => (
                    <tr key={split.split}>
                      <td>
                        <span className="badge">{split.split}</span>
                      </td>
                      <td>{split.count.toLocaleString()}</td>
                      <td>{formatDuration(split.duration_seconds)}</td>
                      <td className="path-cell">{split.path}</td>
                      <td>
                        <a
                          className="button secondary icon-button"
                          href={getDatasetExportFileUrl(
                            split.split,
                            datasetExport.export_id,
                          )}
                          title={`Download ${split.split}.jsonl`}
                        >
                          <Download size={16} aria-hidden="true" />
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <div className="empty-state">
            {loading ? <RefreshCw size={22} aria-hidden="true" /> : "No export yet"}
          </div>
        )}
      </section>

      {datasetExport ? (
        <section className="panel transcript-panel">
          <div className="transcript-heading">
            <h2>Preview</h2>
            <span>{previewRecords.length} shown</span>
          </div>
          <div className="split-tabs">
            {SPLIT_FILTERS.map((split) => (
              <button
                className={activeSplit === split ? "active" : undefined}
                key={split}
                type="button"
                onClick={() => setActiveSplit(split)}
              >
                {split}
              </button>
            ))}
          </div>
          {previewRecords.length > 0 ? (
            <div className="export-preview-list">
              {previewRecords.map((record) => (
                <PreviewRecord key={record.id} record={record} />
              ))}
            </div>
          ) : (
            <div className="empty-state">No preview rows</div>
          )}
        </section>
      ) : null}
    </>
  );
}

function SummaryCell({ label, value }: { label: string; value: string }) {
  return (
    <div className="detail-item export-summary-cell">
      <div className="detail-label">{label}</div>
      <div className="detail-value">{value}</div>
    </div>
  );
}

function PreviewRecord({ record }: { record: ExportPreviewRecord }) {
  return (
    <article className="export-preview-record">
      <div className="export-record-meta">
        <span>{record.split}</span>
        <span>Episode {record.episode_id}</span>
        <span>Chunk {record.chunk_id}</span>
        <span>{formatDuration(record.duration_seconds)}</span>
        <span>{record.speaker_turns.length} turns</span>
      </div>
      <h3>{record.episode.title}</h3>
      <p>{record.text}</p>
      {record.speaker_turns.length > 0 ? (
        <details className="baseline-details">
          <summary>Speaker Turns</summary>
          <pre>{record.speaker_text}</pre>
        </details>
      ) : null}
    </article>
  );
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatDuration(totalSeconds: number) {
  const rounded = Math.round(totalSeconds);
  const hours = Math.floor(rounded / 3600);
  const minutes = Math.floor((rounded % 3600) / 60);
  const seconds = rounded % 60;

  if (hours > 0) {
    return `${hours}:${minutes.toString().padStart(2, "0")}:${seconds
      .toString()
      .padStart(2, "0")}`;
  }

  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}
