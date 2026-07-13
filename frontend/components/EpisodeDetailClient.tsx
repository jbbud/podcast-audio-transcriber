"use client";

import {
  ArrowLeft,
  Captions,
  Download,
  ExternalLink,
  GitBranch,
  RefreshCw,
  RotateCcw,
  Scissors,
  SlidersHorizontal,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent } from "react";

import {
  diarizeEpisodeAudio,
  downloadEpisodeAudio,
  generateEpisodeChunkTurns,
  generateEpisodeChunks,
  getChunkAudioUrl,
  getEpisode,
  getJob,
  listEpisodeChunks,
  listEpisodeSegments,
  listEpisodeSpeakerTurns,
  normalizeEpisodeAudio,
  transcribeEpisodeAudio,
  updateChunk,
  updateEpisodeSpeakerMap,
} from "@/lib/api";
import type {
  Chunk,
  ChunkTurn,
  ChunkUpdate,
  Episode,
  Job,
  ReviewStatus,
  Segment,
  SpeakerTurn,
} from "@/types/episodes";
import { StatusBadge } from "@/components/StatusBadge";

const REVIEW_STATUSES: { value: ReviewStatus; label: string }[] = [
  { value: "unreviewed", label: "Unreviewed" },
  { value: "reviewed", label: "Reviewed" },
  { value: "needs_followup", label: "Needs follow-up" },
  { value: "excluded", label: "Excluded" },
];

const CANONICAL_SPEAKERS = [
  "Benjamin",
  "Oren",
  "Guest",
  "Unknown",
  "Overlap",
  "Ad",
  "Music",
  "Skip",
  "Mixed",
];

type EditableTurn = {
  clientId: string;
  id: number | null;
  startTime: number;
  endTime: number;
  sortOrder: number;
  baselineText: string;
  baselineSpeaker: string;
  correctedText: string;
  correctedSpeaker: string;
  reviewStatus: ReviewStatus;
  notes: string;
  manualSplit: boolean;
  splitSourceTurnId: number | null;
  splitSourceText: string | null;
  sourceSegmentId: number | null;
  sourceSpeakerTurnId: number | null;
  selectionStart: number;
  selectionEnd: number;
};

export function EpisodeDetailClient({ episodeId }: { episodeId: number }) {
  const [episode, setEpisode] = useState<Episode | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [speakerTurns, setSpeakerTurns] = useState<SpeakerTurn[]>([]);
  const [chunks, setChunks] = useState<Chunk[]>([]);
  const [chunksAvailable, setChunksAvailable] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [action, setAction] = useState<
    | "download"
    | "normalize"
    | "transcribe"
    | "diarize"
    | "chunk"
    | "split"
    | "speaker-map"
    | null
  >(null);

  async function loadEpisode() {
    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const episodeResult = await getEpisode(episodeId);
      setEpisode(episodeResult);

      const [segmentResult, speakerTurnResult, chunkResult] =
        await Promise.allSettled([
          listEpisodeSegments(episodeId),
          listEpisodeSpeakerTurns(episodeId),
          listEpisodeChunks(episodeId),
      ]);

      if (segmentResult.status === "fulfilled") {
        setSegments(segmentResult.value);
      } else {
        setSegments([]);
      }

      if (speakerTurnResult.status === "fulfilled") {
        setSpeakerTurns(speakerTurnResult.value);
      } else {
        setSpeakerTurns([]);
      }

      if (chunkResult.status === "fulfilled") {
        setChunksAvailable(true);
        setChunks(chunkResult.value);
      } else {
        setChunksAvailable(false);
        setChunks([]);
        setMessage(
          "Chunks are saved, but the running backend has not loaded the chunks endpoint yet. Restart the backend.",
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load episode");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadEpisode();
  }, [episodeId]);

  async function handleDownload() {
    setAction("download");
    setError(null);
    setMessage(null);
    try {
      const job = await downloadEpisodeAudio(episodeId);
      await waitForEpisodeJob(job, "Audio downloaded");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audio download failed");
    } finally {
      setAction(null);
    }
  }

  async function handleNormalize() {
    setAction("normalize");
    setError(null);
    setMessage(null);
    try {
      const job = await normalizeEpisodeAudio(episodeId);
      await waitForEpisodeJob(job, "Audio normalized");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audio normalization failed");
    } finally {
      setAction(null);
    }
  }

  async function handleTranscribe() {
    setAction("transcribe");
    setError(null);
    setMessage(null);
    try {
      const job = await transcribeEpisodeAudio(episodeId);
      await waitForEpisodeJob(job, "Transcript saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audio transcription failed");
    } finally {
      setAction(null);
    }
  }

  async function handleDiarize() {
    setAction("diarize");
    setError(null);
    setMessage(null);
    try {
      const job = await diarizeEpisodeAudio(episodeId);
      await waitForEpisodeJob(job, "Diarization saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audio diarization failed");
    } finally {
      setAction(null);
    }
  }

  async function handleChunk() {
    setAction("chunk");
    setError(null);
    setMessage(null);
    try {
      const job = await generateEpisodeChunks(episodeId);
      await waitForEpisodeJob(job, "Review chunks generated");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Chunk generation failed");
    } finally {
      setAction(null);
    }
  }

  async function handleChunkTurns() {
    setAction("split");
    setError(null);
    setMessage(null);
    try {
      const response = await generateEpisodeChunkTurns(episodeId);
      setEpisode(response.episode);
      setChunks(response.chunks);
      setMessage(`Created ${response.created_turns} chunk split rows`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Chunk split generation failed",
      );
    } finally {
      setAction(null);
    }
  }

  async function handleChunkUpdate(
    chunkId: number,
    payload: ChunkUpdate,
  ): Promise<Chunk> {
    const updated = await updateChunk(chunkId, payload);
    setChunks((current) =>
      current.map((chunk) => (chunk.id === updated.id ? updated : chunk)),
    );
    return updated;
  }

  async function handleSpeakerMapSave(speakerLabelMap: Record<string, string>) {
    setAction("speaker-map");
    setError(null);
    setMessage(null);
    try {
      const updated = await updateEpisodeSpeakerMap(episodeId, speakerLabelMap);
      setEpisode(updated);
      setMessage("Speaker map saved");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Speaker map save failed");
    } finally {
      setAction(null);
    }
  }

  async function waitForEpisodeJob(initialJob: Job, successMessage: string) {
    let job = initialJob;
    setMessage(jobMessage(job));
    while (job.status === "queued" || job.status === "running") {
      await delay(2000);
      job = await getJob(job.id);
      setMessage(jobMessage(job));
    }

    if (job.status === "failed") {
      throw new Error(job.error_message ?? "Job failed");
    }

    await loadEpisode();
    setMessage(successMessage);
  }

  if (loading) {
    return (
      <div className="panel empty-state">
        <RefreshCw size={22} aria-hidden="true" />
      </div>
    );
  }

  if (error || episode === null) {
    return <div className="panel notice error">{error ?? "Episode not found"}</div>;
  }

  const speakerOptions = buildSpeakerOptions(
    chunks,
    segments,
    episode.speaker_label_map,
  );
  const machineSpeakerLabels = buildMachineSpeakerLabels(chunks, segments);

  return (
    <>
      <div className="page-heading">
        <div>
          <Link className="button secondary" href="/episodes">
            <ArrowLeft size={16} aria-hidden="true" />
            Episodes
          </Link>
          <h1 className="page-title">{episode.title}</h1>
          <p className="page-subtitle">{formatDateTime(episode.published_at)}</p>
        </div>
        <StatusBadge status={episode.status} />
      </div>

      <div className="detail-grid">
        <Detail label="Split" value={episode.split} />
        <Detail label="RSS guid" value={episode.rss_guid ?? "None"} />
        <Detail
          label="Duration"
          value={
            episode.duration_seconds
              ? formatDuration(episode.duration_seconds)
              : "Unknown"
          }
        />
        <Detail label="Enclosure type" value={episode.enclosure_type ?? "Unknown"} />
        <Detail
          label="Enclosure length"
          value={episode.enclosure_length?.toLocaleString() ?? "Unknown"}
        />
        <Detail label="Raw audio" value={episode.local_audio_path ?? "Not downloaded"} />
        <Detail
          label="Normalized audio"
          value={episode.normalized_audio_path ?? "Not normalized"}
        />
      </div>

      <SpeakerMapEditor
        labels={machineSpeakerLabels}
        speakerMap={episode.speaker_label_map ?? {}}
        saving={action === "speaker-map"}
        onSave={handleSpeakerMapSave}
      />

      <section className="panel" style={{ marginTop: 18 }}>
        <div className="ingest-bar">
          <button
            className="button"
            type="button"
            onClick={handleDownload}
            disabled={action !== null}
            title="Download audio"
          >
            <Download size={16} aria-hidden="true" />
            {action === "download" ? "Downloading" : "Download"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleNormalize}
            disabled={action !== null || !episode.local_audio_path}
            title="Normalize audio"
          >
            <SlidersHorizontal size={16} aria-hidden="true" />
            {action === "normalize" ? "Normalizing" : "Normalize"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleTranscribe}
            disabled={action !== null || !episode.normalized_audio_path}
            title="Transcribe audio"
          >
            <Captions size={16} aria-hidden="true" />
            {action === "transcribe" ? "Transcribing" : "Transcribe"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleDiarize}
            disabled={action !== null || !episode.normalized_audio_path}
            title="Diarize speakers"
          >
            <UserRound size={16} aria-hidden="true" />
            {action === "diarize" ? "Diarizing" : "Diarize"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleChunk}
            disabled={
              action !== null ||
              !chunksAvailable ||
              !episode.normalized_audio_path ||
              segments.length === 0
            }
            title="Generate chunks"
          >
            <Scissors size={16} aria-hidden="true" />
            {action === "chunk" ? "Chunking" : "Chunks"}
          </button>
          <button
            className="button secondary"
            type="button"
            onClick={handleChunkTurns}
            disabled={action !== null || !chunksAvailable || chunks.length === 0}
            title="Generate chunk split rows"
          >
            <GitBranch size={16} aria-hidden="true" />
            {action === "split" ? "Splitting" : "Splits"}
          </button>
          <a
            className="button secondary"
            href={episode.enclosure_url}
            target="_blank"
            rel="noreferrer"
          >
            <ExternalLink size={16} aria-hidden="true" />
            Enclosure
          </a>
        </div>
        {message ? <div className="notice">{message}</div> : null}
        {error ? <div className="notice error">{error}</div> : null}
      </section>

      <section className="panel transcript-panel">
        <div className="transcript-heading">
          <h2>Baseline Transcript</h2>
          <span>
            {segments.length} segments / {speakerTurns.length} speaker turns
          </span>
        </div>
        {segments.length > 0 ? (
          <ol className="segment-list">
            {segments.map((segment) => (
              <li key={segment.id} className="segment-row">
                <div className="segment-time">
                  {formatTimestamp(segment.start_time)} -{" "}
                  {formatTimestamp(segment.end_time)}
                </div>
                <div className="segment-text">
                  <span>{segment.baseline_speaker}: </span>
                  {segment.baseline_text}
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <div className="empty-state">No baseline transcript yet</div>
        )}
      </section>

      <section className="panel transcript-panel">
        <div className="transcript-heading">
          <h2>Review Chunks</h2>
          <span>
            {chunks.filter((chunk) => chunk.review_status === "reviewed").length}/
            {chunks.length} reviewed
          </span>
        </div>
        {chunks.length > 0 ? (
          <ol className="segment-list">
            {chunks.map((chunk, index) => (
              <li key={chunk.id} className="segment-row chunk-row">
                <div className="segment-time">
                  {formatTimestamp(chunk.start_time)} -{" "}
                  {formatTimestamp(chunk.end_time)}
                </div>
                <div className="segment-text">
                  <ChunkEditor
                    chunk={chunk}
                    previousChunk={chunks[index - 1] ?? null}
                    nextChunk={chunks[index + 1] ?? null}
                    speakerOptions={speakerOptions}
                    onSave={handleChunkUpdate}
                  />
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <div className="empty-state">No review chunks yet</div>
        )}
      </section>
    </>
  );
}

function ChunkEditor({
  chunk,
  previousChunk,
  nextChunk,
  speakerOptions,
  onSave,
}: {
  chunk: Chunk;
  previousChunk: Chunk | null;
  nextChunk: Chunk | null;
  speakerOptions: string[];
  onSave: (chunkId: number, payload: ChunkUpdate) => Promise<Chunk>;
}) {
  const chunkTurns = chunk.turns ?? [];
  const [correctedText, setCorrectedText] = useState(
    chunk.corrected_text ?? chunk.baseline_text,
  );
  const [correctedSpeaker, setCorrectedSpeaker] = useState(
    chunk.corrected_speaker ?? chunk.baseline_speaker,
  );
  const [reviewStatus, setReviewStatus] = useState<ReviewStatus>(
    normalizeReviewStatus(chunk.review_status),
  );
  const [notes, setNotes] = useState(chunk.notes ?? "");
  const [turnEdits, setTurnEdits] = useState<EditableTurn[]>(() =>
    toEditableTurns(chunkTurns),
  );
  const [saving, setSaving] = useState(false);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [playbackRate, setPlaybackRate] = useState(1);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const hasTurnSplits = turnEdits.length > 0;

  useEffect(() => {
    setCorrectedText(chunk.corrected_text ?? chunk.baseline_text);
    setCorrectedSpeaker(chunk.corrected_speaker ?? chunk.baseline_speaker);
    setReviewStatus(normalizeReviewStatus(chunk.review_status));
    setNotes(chunk.notes ?? "");
    setTurnEdits(toEditableTurns(chunkTurns));
    setSaveMessage(null);
    setSaveError(null);
  }, [chunk.id, chunk.updated_at]);

  function updateTurnEdit(clientId: string, patch: Partial<EditableTurn>) {
    setTurnEdits((current) =>
      current.map((turn) =>
        turn.clientId === clientId
          ? {
              ...turn,
              ...patch,
            }
          : turn,
      ),
    );
  }

  function handleSplitTurn(clientId: string) {
    const turnIndex = turnEdits.findIndex((turn) => turn.clientId === clientId);
    const turn = turnEdits[turnIndex];
    if (!turn) {
      return;
    }

    const text = turn.correctedText;
    const start = turn.selectionStart;
    const end = turn.selectionEnd;
    const pieces =
      start === end
        ? [
            trimPiece(text, 0, start),
            trimPiece(text, start, text.length),
          ]
        : [
            trimPiece(text, 0, start),
            trimPiece(text, start, end),
            trimPiece(text, end, text.length),
          ];
    const usablePieces = pieces.filter((piece) => piece.text.length > 0);

    if (usablePieces.length < 2) {
      setSaveMessage(null);
      setSaveError("Select text or place the cursor inside the turn before splitting");
      return;
    }

    const replacementTurns = usablePieces.map((piece, index) =>
      buildSplitTurn(turn, piece, index),
    );
    setSaveError(null);
    setSaveMessage(null);
    setTurnEdits((current) => [
      ...current.slice(0, turnIndex),
      ...replacementTurns,
      ...current.slice(turnIndex + 1),
    ]);
  }

  async function handleSave() {
    setSaving(true);
    setSaveMessage(null);
    setSaveError(null);
    try {
      const payload: ChunkUpdate = {
        review_status: reviewStatus,
        notes,
      };

      if (hasTurnSplits) {
        payload.replace_turns = true;
        payload.turns = turnEdits.map((turn, index) => ({
          id: turn.id,
          start_time: turn.startTime,
          end_time: turn.endTime,
          sort_order: index + 1,
          baseline_text: turn.baselineText,
          baseline_speaker: turn.baselineSpeaker,
          corrected_text: turn.correctedText,
          corrected_speaker: turn.correctedSpeaker,
          review_status: turn.reviewStatus,
          notes: turn.notes,
          manual_split: turn.manualSplit,
          split_source_turn_id: turn.splitSourceTurnId,
          split_source_text: turn.splitSourceText,
          source_segment_id: turn.sourceSegmentId,
          source_speaker_turn_id: turn.sourceSpeakerTurnId,
        }));
      } else {
        payload.corrected_text = correctedText;
        payload.corrected_speaker = correctedSpeaker;
      }

      const updated = await onSave(chunk.id, payload);
      setCorrectedText(updated.corrected_text ?? updated.baseline_text);
      setCorrectedSpeaker(updated.corrected_speaker ?? updated.baseline_speaker);
      setReviewStatus(normalizeReviewStatus(updated.review_status));
      setNotes(updated.notes ?? "");
      setTurnEdits(toEditableTurns(updated.turns));
      setSaveMessage("Saved");
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Save failed");
    } finally {
      setSaving(false);
    }
  }

  function handleReplay() {
    if (!audioRef.current) {
      return;
    }
    audioRef.current.currentTime = 0;
    void audioRef.current.play();
  }

  function handlePlaybackRate(nextRate: number) {
    setPlaybackRate(nextRate);
    if (audioRef.current) {
      audioRef.current.playbackRate = nextRate;
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.ctrlKey && event.key === "Enter") {
      event.preventDefault();
      void handleSave();
      return;
    }
    if (event.altKey && event.key.toLowerCase() === "r") {
      event.preventDefault();
      setReviewStatus("reviewed");
      setTurnEdits((current) =>
        current.map((turn) => ({ ...turn, reviewStatus: "reviewed" })),
      );
      return;
    }
    if (event.altKey && event.key.toLowerCase() === "p") {
      event.preventDefault();
      if (audioRef.current?.paused) {
        void audioRef.current.play();
      } else {
        audioRef.current?.pause();
      }
    }
  }

  const hasTurnCorrection = turnEdits.some(
    (turn) =>
      (turn.correctedText && turn.correctedText !== turn.baselineText) ||
      (turn.correctedSpeaker && turn.correctedSpeaker !== turn.baselineSpeaker),
  );
  const hasCorrection = Boolean(
    hasTurnCorrection ||
    (chunk.corrected_text && chunk.corrected_text !== chunk.baseline_text) ||
      (chunk.corrected_speaker &&
        chunk.corrected_speaker !== chunk.baseline_speaker),
  );

  return (
    <div className="chunk-editor" onKeyDown={handleKeyDown}>
      <div className="chunk-meta">
        <span>{chunk.corrected_speaker ?? chunk.baseline_speaker}</span>
        <span>{chunk.review_status}</span>
        <span>{formatDuration(chunk.end_time - chunk.start_time)}</span>
      </div>
      {chunk.audio_chunk_path ? (
        <div className="chunk-audio-block">
          <audio
            ref={audioRef}
            className="chunk-audio"
            controls
            preload="none"
            src={getChunkAudioUrl(chunk.id)}
            onLoadedMetadata={(event) => {
              event.currentTarget.playbackRate = playbackRate;
            }}
          />
          <div className="audio-tools" aria-label="Audio controls">
            <button
              className="button secondary icon-button small-icon-button"
              type="button"
              onClick={handleReplay}
              title="Replay chunk"
            >
              <RotateCcw size={14} aria-hidden="true" />
            </button>
            {[0.75, 1, 1.25].map((rate) => (
              <button
                className={
                  playbackRate === rate
                    ? "button small-button"
                    : "button secondary small-button"
                }
                key={rate}
                type="button"
                onClick={() => handlePlaybackRate(rate)}
                title={`Set playback speed to ${rate}x`}
              >
                {rate}x
              </button>
            ))}
          </div>
        </div>
      ) : null}
      {previousChunk || nextChunk ? (
        <div className="chunk-context">
          {previousChunk ? (
            <ContextSnippet label="Previous" chunk={previousChunk} />
          ) : null}
          {nextChunk ? <ContextSnippet label="Next" chunk={nextChunk} /> : null}
        </div>
      ) : null}
      {hasTurnSplits ? (
        <div className="chunk-turn-list">
          {turnEdits.map((edit, index) => {
            const hasSelection = edit.selectionStart !== edit.selectionEnd;
            return (
              <div className="chunk-turn-row" key={edit.clientId}>
                <div className="chunk-turn-header">
                  <span>
                    {formatTimestamp(edit.startTime)} -{" "}
                    {formatTimestamp(edit.endTime)}
                  </span>
                  <span>{edit.correctedSpeaker}</span>
                </div>
                <textarea
                  className="chunk-textarea"
                  value={edit.correctedText}
                  onChange={(event) =>
                    updateTurnEdit(edit.clientId, {
                      correctedText: event.target.value,
                      selectionStart: event.currentTarget.selectionStart,
                      selectionEnd: event.currentTarget.selectionEnd,
                    })
                  }
                  onSelect={(event) =>
                    updateTurnEdit(edit.clientId, {
                      selectionStart: event.currentTarget.selectionStart,
                      selectionEnd: event.currentTarget.selectionEnd,
                    })
                  }
                  rows={3}
                  aria-label="Corrected speaker turn transcript"
                />
                <div className="turn-actions">
                  <button
                    className="button secondary small-button"
                    type="button"
                    onClick={() => handleSplitTurn(edit.clientId)}
                    title={
                      hasSelection
                        ? "Extract selected text into its own speaker split"
                        : "Split this speaker turn at the cursor"
                    }
                  >
                    <Scissors size={14} aria-hidden="true" />
                    {hasSelection ? "Split Selection" : "Split At Cursor"}
                  </button>
                  <span>{index + 1}</span>
                </div>
                <div className="chunk-controls">
                  <label className="chunk-field">
                    <span>Speaker</span>
                    <select
                      className="input"
                      value={edit.correctedSpeaker}
                      onChange={(event) =>
                        updateTurnEdit(edit.clientId, {
                          correctedSpeaker: event.target.value,
                        })
                      }
                    >
                      {speakerOptions.map((speaker) => (
                        <option key={speaker} value={speaker}>
                          {speaker}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="chunk-field">
                    <span>Status</span>
                    <select
                      className="input"
                      value={edit.reviewStatus}
                      onChange={(event) =>
                        updateTurnEdit(edit.clientId, {
                          reviewStatus: event.target.value as ReviewStatus,
                        })
                      }
                    >
                      {REVIEW_STATUSES.map((status) => (
                        <option key={status.value} value={status.value}>
                          {status.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <label className="chunk-field">
                  <span>Turn Notes</span>
                  <textarea
                    className="chunk-notes"
                    value={edit.notes}
                    onChange={(event) =>
                      updateTurnEdit(edit.clientId, {
                        notes: event.target.value,
                      })
                    }
                    rows={2}
                  />
                </label>
              </div>
            );
          })}
        </div>
      ) : (
        <>
          <textarea
            className="chunk-textarea"
            value={correctedText}
            onChange={(event) => setCorrectedText(event.target.value)}
            rows={4}
            aria-label="Corrected chunk transcript"
          />
          <div className="chunk-controls">
            <label className="chunk-field">
              <span>Speaker</span>
              <select
                className="input"
                value={correctedSpeaker}
                onChange={(event) => setCorrectedSpeaker(event.target.value)}
              >
                {speakerOptions.map((speaker) => (
                  <option key={speaker} value={speaker}>
                    {speaker}
                  </option>
                ))}
              </select>
            </label>
            <label className="chunk-field">
              <span>Status</span>
              <select
                className="input"
                value={reviewStatus}
                onChange={(event) =>
                  setReviewStatus(event.target.value as ReviewStatus)
                }
              >
                {REVIEW_STATUSES.map((status) => (
                  <option key={status.value} value={status.value}>
                    {status.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </>
      )}
      {hasTurnSplits ? (
        <div className="chunk-controls single">
          <label className="chunk-field">
            <span>Chunk Status</span>
            <select
              className="input"
              value={reviewStatus}
              onChange={(event) =>
                setReviewStatus(event.target.value as ReviewStatus)
              }
            >
              {REVIEW_STATUSES.map((status) => (
                <option key={status.value} value={status.value}>
                  {status.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : null}
      <label className="chunk-field">
        <span>Chunk Notes</span>
        <textarea
          className="chunk-notes"
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          rows={2}
        />
      </label>
      {hasCorrection ? (
        <details className="baseline-details">
          <summary>Baseline</summary>
          <p>{chunk.baseline_text}</p>
        </details>
      ) : null}
      <div className="chunk-save-row">
        <button
          className="button secondary"
          type="button"
          onClick={handleSave}
          disabled={saving}
        >
          {saving ? "Saving" : "Save"}
        </button>
        {saveMessage ? <span className="save-message">{saveMessage}</span> : null}
        {saveError ? <span className="save-error">{saveError}</span> : null}
      </div>
    </div>
  );
}

function SpeakerMapEditor({
  labels,
  speakerMap,
  saving,
  onSave,
}: {
  labels: string[];
  speakerMap: Record<string, string>;
  saving: boolean;
  onSave: (speakerLabelMap: Record<string, string>) => Promise<void>;
}) {
  const [draftMap, setDraftMap] = useState<Record<string, string>>(speakerMap);

  useEffect(() => {
    setDraftMap(speakerMap);
  }, [speakerMap]);

  function updateLabel(sourceLabel: string, speakerName: string) {
    setDraftMap((current) => ({
      ...current,
      [sourceLabel]: speakerName,
    }));
  }

  async function handleSave() {
    const nextMap = Object.fromEntries(
      labels.map((label) => [label, draftMap[label] || label]),
    );
    await onSave(nextMap);
  }

  return (
    <section className="panel speaker-map-panel">
      <div className="transcript-heading">
        <h2>Speaker Map</h2>
        <span>{labels.length} detected labels</span>
      </div>
      {labels.length > 0 ? (
        <div className="speaker-map-list">
          {labels.map((label) => (
            <label className="speaker-map-row" key={label}>
              <span>{label}</span>
              <select
                className="input"
                value={draftMap[label] || label}
                onChange={(event) => updateLabel(label, event.target.value)}
              >
                {[...CANONICAL_SPEAKERS, label]
                  .filter((value, index, options) => options.indexOf(value) === index)
                  .map((speaker) => (
                    <option key={speaker} value={speaker}>
                      {speaker}
                    </option>
                  ))}
              </select>
            </label>
          ))}
          <div className="chunk-save-row">
            <button
              className="button secondary"
              type="button"
              onClick={handleSave}
              disabled={saving}
            >
              {saving ? "Saving" : "Save Speaker Map"}
            </button>
          </div>
        </div>
      ) : (
        <div className="empty-state compact-empty">No diarization labels yet</div>
      )}
    </section>
  );
}

function toEditableTurns(turns: ChunkTurn[]): EditableTurn[] {
  return [...turns]
    .sort((a, b) => a.sort_order - b.sort_order)
    .map((turn) => ({
      clientId: `turn-${turn.id}`,
      id: turn.id,
      startTime: turn.start_time,
      endTime: turn.end_time,
      sortOrder: turn.sort_order,
      baselineText: turn.baseline_text,
      baselineSpeaker: turn.baseline_speaker,
      correctedText: turn.corrected_text ?? turn.baseline_text,
      correctedSpeaker: turn.corrected_speaker ?? turn.baseline_speaker,
      reviewStatus: normalizeReviewStatus(turn.review_status),
      notes: turn.notes ?? "",
      manualSplit: turn.manual_split,
      splitSourceTurnId: turn.split_source_turn_id,
      splitSourceText: turn.split_source_text,
      sourceSegmentId: turn.source_segment_id,
      sourceSpeakerTurnId: turn.source_speaker_turn_id,
      selectionStart: 0,
      selectionEnd: 0,
    }));
}

function ContextSnippet({
  label,
  chunk,
}: {
  label: "Previous" | "Next";
  chunk: Chunk;
}) {
  const text = chunk.corrected_text ?? chunk.baseline_text;
  return (
    <div className="context-snippet">
      <span>
        {label} / {formatTimestamp(chunk.start_time)} -{" "}
        {formatTimestamp(chunk.end_time)}
      </span>
      <p>{truncateText(text, 180)}</p>
    </div>
  );
}

type TextPiece = {
  text: string;
  startOffset: number;
  endOffset: number;
  sourceLength: number;
};

function trimPiece(text: string, startOffset: number, endOffset: number): TextPiece {
  const raw = text.slice(startOffset, endOffset);
  const withoutLeading = raw.trimStart();
  const leadingTrimmed = raw.length - withoutLeading.length;
  const trimmed = withoutLeading.trimEnd();
  const trailingTrimmed = withoutLeading.length - trimmed.length;

  return {
    text: trimmed,
    startOffset: startOffset + leadingTrimmed,
    endOffset: endOffset - trailingTrimmed,
    sourceLength: text.length,
  };
}

function buildSplitTurn(
  sourceTurn: EditableTurn,
  piece: TextPiece,
  index: number,
): EditableTurn {
  return {
    clientId: `manual-${sourceTurn.clientId}-${Date.now()}-${index}`,
    id: null,
    startTime: timeAtTextOffset(sourceTurn, piece.startOffset, piece.sourceLength),
    endTime: timeAtTextOffset(sourceTurn, piece.endOffset, piece.sourceLength),
    sortOrder: sourceTurn.sortOrder + index + 1,
    baselineText: piece.text,
    baselineSpeaker: sourceTurn.correctedSpeaker,
    correctedText: piece.text,
    correctedSpeaker: sourceTurn.correctedSpeaker,
    reviewStatus: sourceTurn.reviewStatus,
    notes: index === 0 ? sourceTurn.notes : "",
    manualSplit: true,
    splitSourceTurnId: sourceTurn.id,
    splitSourceText: sourceTurn.splitSourceText ?? sourceTurn.baselineText,
    sourceSegmentId: sourceTurn.sourceSegmentId,
    sourceSpeakerTurnId: sourceTurn.sourceSpeakerTurnId,
    selectionStart: 0,
    selectionEnd: 0,
  };
}

function timeAtTextOffset(
  turn: EditableTurn,
  offset: number,
  sourceLength: number,
) {
  const ratio = sourceLength > 0 ? offset / sourceLength : 0;
  return turn.startTime + (turn.endTime - turn.startTime) * ratio;
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="detail-item">
      <div className="detail-label">{label}</div>
      <div className="detail-value">{value}</div>
    </div>
  );
}

function formatDateTime(value: string | null) {
  if (!value) {
    return "Unknown publication date";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "long",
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

function formatTimestamp(totalSeconds: number) {
  const rounded = Math.max(0, Math.floor(totalSeconds));
  const minutes = Math.floor(rounded / 60);
  const seconds = rounded % 60;
  return `${minutes.toString().padStart(2, "0")}:${seconds
    .toString()
    .padStart(2, "0")}`;
}

function normalizeReviewStatus(value: string): ReviewStatus {
  return REVIEW_STATUSES.some((status) => status.value === value)
    ? (value as ReviewStatus)
    : "unreviewed";
}

function truncateText(value: string, maxLength: number) {
  if (value.length <= maxLength) {
    return value;
  }
  return `${value.slice(0, maxLength).trimEnd()}...`;
}

function buildSpeakerOptions(
  chunks: Chunk[],
  segments: Segment[],
  speakerMap: Record<string, string> | null,
) {
  const speakers = new Set(CANONICAL_SPEAKERS);
  for (const speaker of Object.values(speakerMap ?? {})) {
    if (speaker) {
      speakers.add(speaker);
    }
  }
  for (const segment of segments) {
    if (segment.baseline_speaker) {
      speakers.add(segment.baseline_speaker);
    }
  }
  for (const chunk of chunks) {
    if (chunk.baseline_speaker) {
      speakers.add(chunk.baseline_speaker);
    }
    if (chunk.corrected_speaker) {
      speakers.add(chunk.corrected_speaker);
    }
    for (const turn of chunk.turns ?? []) {
      if (turn.baseline_speaker) {
        speakers.add(turn.baseline_speaker);
      }
      if (turn.corrected_speaker) {
        speakers.add(turn.corrected_speaker);
      }
    }
  }
  return [
    ...CANONICAL_SPEAKERS,
    ...[...speakers]
      .filter((speaker) => !CANONICAL_SPEAKERS.includes(speaker))
      .sort((a, b) => a.localeCompare(b)),
  ];
}

function buildMachineSpeakerLabels(chunks: Chunk[], segments: Segment[]) {
  const labels = new Set<string>();
  for (const segment of segments) {
    addMachineSpeakerLabel(labels, segment.baseline_speaker);
  }
  for (const chunk of chunks) {
    addMachineSpeakerLabel(labels, chunk.baseline_speaker);
    addMachineSpeakerLabel(labels, chunk.corrected_speaker);
    for (const turn of chunk.turns ?? []) {
      addMachineSpeakerLabel(labels, turn.baseline_speaker);
      addMachineSpeakerLabel(labels, turn.corrected_speaker);
    }
  }
  return [...labels].sort((a, b) => a.localeCompare(b));
}

function addMachineSpeakerLabel(labels: Set<string>, value: string | null) {
  if (!value || CANONICAL_SPEAKERS.includes(value)) {
    return;
  }
  if (value.toUpperCase().startsWith("SPEAKER_")) {
    labels.add(value);
  }
}

function jobMessage(job: Job) {
  const progress = Math.round(job.progress * 100);
  const label = job.job_type.replaceAll("_", " ");
  return `${label} ${job.status} (${progress}%)`;
}

function delay(milliseconds: number) {
  return new Promise((resolve) => window.setTimeout(resolve, milliseconds));
}
